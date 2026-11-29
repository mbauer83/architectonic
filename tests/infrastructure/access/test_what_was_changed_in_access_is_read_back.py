"""What was changed in who may do what, read back — and undone as a change like any other. [G8]

The assignment history and the revocation journal are read as one history, newest first: roles with who
gave or took them, and from the journal everything else that gave or took access. A role is listed once.
Each change is shown to whoever administers where it happened; everything about an account, a token or a
grant is the deployment's. Undoing is not a route: the inverse change goes to the list of changes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.identity.accounts import add_member, create_group, disable_account
from src.application.identity.tokens import mint_token, revoke_token
from src.domain.clock import epoch_seconds
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_HISTORY = "/admin/api/access/changes"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path)
    account(served.identity, "olga", administrator=True, role=None)
    account(served.identity, "erin", role=ADMIN)
    return served


def _as(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _items(answer: Any) -> list[dict[str, Any]]:
    assert answer.status_code == 200, answer.text
    return list(answer.json()["items"])


def _given_by(served: ServedAccounts, browser: Any, who: str, role: str) -> None:
    put = browser.put(f"/admin/api/access/engagement-roles/account/{who}/{role}", headers=served.page_headers)
    assert put.status_code == 204, put.text


def _everything_changed(served: ServedAccounts) -> dict[str, str]:
    """A role given by an engagement's admin, a membership, a token revoked, an account disabled."""
    ada = account(served.identity, "ada", role=None)
    ben = account(served.identity, "ben", role=None)
    _given_by(served, _as(served, "erin"), ada.id, READER)
    team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
    add_member(served.identity, team.id, ada.id, now=epoch_seconds())
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}))
    token = mint_token(served.identity, ada.id, name="agent", scope=scope, now=epoch_seconds()).record
    revoke_token(served.identity, token.id, on_behalf_of=None, now=epoch_seconds())
    disable_account(served.identity, ben.id, now=epoch_seconds())
    return {"ada": ada.id, "ben": ben.id, "team": team.id, "token": token.id}


def test_a_system_administrator_reads_every_change_newest_first(served: ServedAccounts) -> None:
    ids = _everything_changed(served)
    erin_id = _as(served, "erin").get("/api/access/me").json()["principal"]["id"]

    rows = _items(_as(served, "olga").get(_HISTORY, params={"limit": 500}))

    assert [row["at"] for row in rows] == sorted((row["at"] for row in rows), reverse=True)
    of_ada = [row for row in rows if row["subject"].get("subject_id") == ids["ada"]]
    [given] = [row for row in of_ada if row["kind"] == "assignment-added"]
    assert given["by"] == erin_id and given["subject"]["role"] == READER
    assert (given["engagement"], given["space"]) == (ENGAGEMENT, None)
    kinds = {row["kind"] for row in rows}
    assert {"membership-added", "token-revoked", "account-disabled"} <= kinds
    assert len(of_ada) == 1, "a role once, from the history, and not again from the journal"


def test_an_engagements_administrator_reads_what_happened_in_the_engagement_only(served: ServedAccounts) -> None:
    ids = _everything_changed(served)

    rows = _items(_as(served, "erin").get(_HISTORY, params={"limit": 500}))

    kinds = {row["kind"] for row in rows}
    assert {"assignment-added", "membership-added"} <= kinds
    assert not kinds & {"token-revoked", "account-disabled"}, "an account's own changes are the deployment's"
    assert all(row["engagement"] == ENGAGEMENT for row in rows if row["kind"].startswith("assignment-"))
    assert ids["ben"] not in {value for row in rows for value in row["subject"].values()}


def test_nobody_who_administers_nothing_reads_it(served: ServedAccounts) -> None:
    account(served.identity, "wes", role=WRITER)

    assert _as(served, "wes").get(_HISTORY).status_code == 403


def test_it_is_narrowed_by_kind_subject_and_time(served: ServedAccounts) -> None:
    ids = _everything_changed(served)
    olga = _as(served, "olga")
    rows = _items(olga.get(_HISTORY, params={"limit": 500}))
    first, last = min(row["at"] for row in rows), max(row["at"] for row in rows)

    by_kind = _items(olga.get(_HISTORY, params={"kind": "token-revoked"}))
    by_subject = _items(olga.get(_HISTORY, params={"subject": ids["team"]}))
    before = olga.get(_HISTORY, params={"to": first})
    within = olga.get(_HISTORY, params={"from": first, "to": last + 1, "limit": 500})

    assert [row["subject"] for row in by_kind] == [{"token": ids["token"]}]
    assert [row["kind"] for row in by_subject] == ["membership-added"]
    assert before.json()["total"] == 0
    assert within.json()["total"] == len(rows)


def test_a_change_is_undone_by_sending_its_inverse_to_the_list_of_changes(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=None)
    erin = _as(served, "erin")
    _given_by(served, erin, ada.id, WRITER)
    [given] = _items(erin.get(_HISTORY, params={"subject": ada.id, "kind": "assignment-added"}))
    inverse = {
        "kind": "remove_role", "subject_kind": given["subject"]["subject_kind"],
        "subject_id": given["subject"]["subject_id"], "role": given["subject"]["role"], "space": given["space"],
    }

    body = {"changes": [inverse]}
    previewed = erin.post(_HISTORY, json=body, params={"preview": "true"}, headers=served.page_headers)
    made = erin.post(_HISTORY, json=body, headers=served.page_headers)

    assert previewed.status_code == 200 and previewed.json()["made"] == 0, previewed.text
    assert made.status_code == 200 and made.json()["made"] == 1, made.text
    [taken] = _items(erin.get(_HISTORY, params={"subject": ada.id, "kind": "assignment-removed"}))
    assert taken["subject"] == given["subject"]
