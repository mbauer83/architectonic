"""Where a caller is logged in, and logging out from somewhere else. [G4]

A session's row has a name that is not its credential, so a list of them can be shown and one can be
ended by naming it. The list is the caller's own; another account's session is not found; and a token
neither reads where its owner is logged in nor logs them out.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.identity.tokens import mint_token
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_SESSIONS = "/api/access/sessions"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path)
    account(served.identity, "ada")
    account(served.identity, "ben")
    return served


def _logged_in(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(browser: Any) -> list[dict[str, Any]]:
    answer = browser.get(_SESSIONS)
    assert answer.status_code == 200, answer.text
    return list(answer.json()["items"])


def _admitted(browser: Any) -> bool:
    return bool(browser.get("/api/access/me").json()["authenticated"])


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
def test_the_list_is_the_callers_own_and_says_which_one_this_is(served: ServedAccounts) -> None:
    at_work, at_home, _bens = _logged_in(served, "ada"), _logged_in(served, "ada"), _logged_in(served, "ben")

    listed = _listed(at_work)

    assert len(listed) == 2
    assert [session["current"] for session in listed].count(True) == 1
    [this] = [session for session in listed if session["current"]]
    [other] = [session for session in _listed(at_home) if session["current"]]
    assert this["id"] != other["id"] and {this["id"], other["id"]} == {session["id"] for session in listed}


def test_a_sessions_name_is_not_its_credential(served: ServedAccounts) -> None:
    at_work = _logged_in(served, "ada")
    [this] = _listed(at_work)

    stranger = served.client()
    stranger.cookies.set(next(iter(at_work.cookies.keys())), this["id"])

    assert not _admitted(stranger)


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
def test_one_is_ended_by_name_and_its_browser_is_logged_out(served: ServedAccounts) -> None:
    at_work, at_home = _logged_in(served, "ada"), _logged_in(served, "ada")
    [homes] = [session for session in _listed(at_home) if session["current"]]

    ended = at_work.delete(f"{_SESSIONS}/{homes['id']}", headers=served.page_headers)

    assert ended.status_code == 204, ended.text
    assert not _admitted(at_home) and _admitted(at_work)
    assert [session["id"] for session in _listed(at_work)] != [homes["id"]]


def test_another_accounts_session_is_not_found_and_stays(served: ServedAccounts) -> None:
    adas, bens = _logged_in(served, "ada"), _logged_in(served, "ben")
    [of_ben] = _listed(bens)

    refused = adas.delete(f"{_SESSIONS}/{of_ben['id']}", headers=served.page_headers)
    unknown = adas.delete(f"{_SESSIONS}/ses_0000000000000000", headers=served.page_headers)

    assert refused.status_code == unknown.status_code == 404
    assert refused.json()["detail"]["code"] == unknown.json()["detail"]["code"]
    assert _admitted(bens)


def test_all_the_others_are_ended_and_this_one_stays(served: ServedAccounts) -> None:
    at_work, at_home, on_the_phone, bens = (_logged_in(served, login) for login in ("ada", "ada", "ada", "ben"))

    ended = at_work.delete(_SESSIONS, headers=served.page_headers)

    assert ended.status_code == 204, ended.text
    assert _admitted(at_work) and not _admitted(at_home) and not _admitted(on_the_phone)
    assert _admitted(bens), "nobody else's"
    assert [session["current"] for session in _listed(at_work)] == [True]


@pytest.mark.parametrize("method", ["get", "delete"])
def test_a_token_neither_reads_nor_ends_its_owners_sessions(served: ServedAccounts, method: str) -> None:
    at_work = _logged_in(served, "ada")
    [this] = _listed(at_work)
    ada = at_work.get("/api/access/me").json()["principal"]["id"]
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
    token = {"Authorization": f"Bearer {mint_token(served.identity, ada, name='agent', scope=scope, now=NOW).text}"}
    agent = served.client()

    answers = [getattr(agent, method)(_SESSIONS, headers=token)]
    if method == "delete":
        answers.append(agent.delete(f"{_SESSIONS}/{this['id']}", headers=token))

    assert [answer.status_code for answer in answers] == [403] * len(answers), [answer.text for answer in answers]
    assert _admitted(at_work)


def _ended_by(served: ServedAccounts, admin: Any, account_id: str, **asked: str) -> Any:
    return admin.patch(
        f"/admin/api/access/accounts/{account_id}", json={"end_sessions": True}, params=asked or None,
        headers=served.page_headers,
    )


def test_a_system_administrator_logs_an_account_out_everywhere_and_leaves_its_tokens(served: ServedAccounts) -> None:
    account(served.identity, "olga", administrator=True, role=None)
    at_work, at_home, bens = _logged_in(served, "ada"), _logged_in(served, "ada"), _logged_in(served, "ben")
    ada = at_work.get("/api/access/me").json()["principal"]["id"]
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}))
    token = {"Authorization": f"Bearer {mint_token(served.identity, ada, name='agent', scope=scope, now=NOW).text}"}
    olga = _logged_in(served, "olga")

    previewed = _ended_by(served, olga, ada, preview="true")
    assert previewed.status_code == 200 and _admitted(at_work), "a preview ends nothing"
    ended = _ended_by(served, olga, ada)

    assert ended.status_code == 200, ended.text
    assert not _admitted(at_work) and not _admitted(at_home)
    assert _admitted(bens), "nobody else's"
    assert served.client().get("/api/access/tokens", headers=token).status_code == 200, "its tokens keep working"


def test_only_a_system_administrator_logs_another_account_out(served: ServedAccounts) -> None:
    at_work, bens = _logged_in(served, "ada"), _logged_in(served, "ben")
    ada = at_work.get("/api/access/me").json()["principal"]["id"]

    assert _ended_by(served, bens, ada).status_code == 403
    assert _admitted(at_work)
