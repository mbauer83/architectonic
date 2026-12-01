"""Every change record names the principal that made it. [stage 5: "Someone disabled Tom Becker"]

A disable made in a list of changes and a member added to a group were written to the change history
without an author, so the page could only say "Someone". Each path that writes a record is held here
to naming the caller who made the change.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_CHANGES = "/admin/api/access/changes"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _as(served: ServedAccounts, login: str, **made: Any) -> tuple[Any, str]:
    who = account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, str(who.id)


def _authors(browser: Any, kind: str) -> list[str | None]:
    return [row["by"] for row in browser.get(_CHANGES).json()["items"] if row["kind"] == kind]


def test_a_disable_made_in_a_list_names_its_maker(served: ServedAccounts) -> None:
    olga, olga_id = _as(served, "olga", administrator=True, role=None)
    tom = account(served.identity, "tom")

    made = olga.post(_CHANGES, json={"changes": [{"kind": "disable_account", "account_id": tom.id}]},
                     headers=served.page_headers)

    assert made.status_code == 200, made.text
    assert _authors(olga, "account-disabled") == [olga_id]


def test_a_disable_and_an_enable_at_the_accounts_own_address_name_their_maker(served: ServedAccounts) -> None:
    olga, olga_id = _as(served, "olga", administrator=True, role=None)
    tom = account(served.identity, "tom")
    page = served.page_headers

    olga.patch(f"/admin/api/access/accounts/{tom.id}", json={"state": "disabled"}, headers=page)
    olga.patch(f"/admin/api/access/accounts/{tom.id}", json={"state": "active"}, headers=page)

    assert (_authors(olga, "account-disabled"), _authors(olga, "account-enabled")) == ([olga_id], [olga_id])


def test_a_member_added_and_taken_out_names_who_did_it(served: ServedAccounts) -> None:
    erin, erin_id = _as(served, "erin", role=ADMIN)
    tom = account(served.identity, "tom")
    page = served.page_headers
    team = erin.post("/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=page).json()

    erin.put(f"/admin/api/access/groups/{team['id']}/members/{tom.id}", headers=page)
    erin.delete(f"/admin/api/access/groups/{team['id']}/members/{tom.id}", headers=page)

    assert (_authors(erin, "membership-added"), _authors(erin, "membership-removed")) == ([erin_id], [erin_id])


def test_a_token_revoked_by_an_administrator_names_them(served: ServedAccounts) -> None:
    from src.application.identity.tokens import mint_token  # noqa: PLC0415
    from src.domain.identity.token_scope import TokenScope  # noqa: PLC0415
    from tests.support.identity_fixtures import ENGAGEMENT, NOW  # noqa: PLC0415

    olga, olga_id = _as(served, "olga", administrator=True, role=None)
    tom = account(served.identity, "tom")
    token = mint_token(served.identity, tom.id, name="agent", scope=TokenScope(engagements=frozenset({ENGAGEMENT})),
                       now=NOW)

    revoked = olga.delete(f"/admin/api/access/tokens/{token.record.id}", headers=served.page_headers)

    assert revoked.status_code == 204, revoked.text
    assert _authors(olga, "token-revoked") == [olga_id]


def test_no_record_a_request_makes_is_without_an_author(served: ServedAccounts) -> None:
    olga, _ = _as(served, "olga", administrator=True, role=None)
    tom = account(served.identity, "tom")
    page = served.page_headers
    olga.post(_CHANGES, json={"changes": [{"kind": "disable_account", "account_id": tom.id}]}, headers=page)
    olga.patch(f"/admin/api/access/accounts/{tom.id}", json={"state": "active"}, headers=page)
    olga.post(f"/admin/api/access/accounts/{tom.id}/password-links", json={"sign_out": False}, headers=page)

    rows = olga.get(_CHANGES).json()["items"]

    assert rows and [row for row in rows if row["by"] is None] == []
