"""Why an account may or may not read or write in a place, and whom to ask. [G1, G2, G18]

A cell of the grid is explained by the scope mask's own answer for it: the roles that decided are given
back as roles, the other deciding policies by id. Without a kind the answer is the grid of the place.
About oneself anyone logged in may ask, under their own credential; about someone else, only who
administers the place. Every answer names who may give roles there.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import Grant
from src.application.identity.accounts import add_member, create_group
from src.application.identity.roles import assign_role
from src.application.identity.tokens import mint_token
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_WHY = "/api/access/explanation"
_SPACE = "storefront"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    """Ada reads the engagement and writes the space through a group; Erin administers the engagement."""
    served = serving_accounts(tmp_path)
    account(served.identity, "olga", administrator=True, role=None)
    account(served.identity, "erin", role=ADMIN)
    ada = account(served.identity, "ada", role=READER)
    account(served.identity, "ben", role=READER)
    team = create_group(served.identity, name="storefront team", scope="engagement", engagement=ENGAGEMENT)
    add_member(served.identity, team.id, ada.id, now=epoch_seconds())
    grant = Grant("group", team.id, WRITER, GrantScope(ENGAGEMENT, _SPACE))
    assign_role(served.identity, grant, actor="test", now=epoch_seconds())
    return served


def _as(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _id(served: ServedAccounts, login: str) -> str:
    with served.identity.store.reading() as view:
        found = view.account_by_login(login)
    assert found is not None
    return found.id


def _asked(browser: Any, **query: Any) -> dict[str, Any]:
    answer = browser.get(_WHY, params=query)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _decisions(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {decided["action"]: decided for decided in answer["decisions"]}


def test_a_cell_says_which_role_decided_it(served: ServedAccounts) -> None:
    answer = _asked(_as(served, "ada"), space=_SPACE, kind="diagram")

    decided = _decisions(answer)
    assert decided["read"]["permitted"] and decided["write"]["permitted"]
    [writer] = decided["write"]["grants"]
    assert (writer["subject_kind"], writer["role"], writer["space"]) == ("group", WRITER, _SPACE)
    assert all(not policy.startswith("grant:") for policy in decided["write"]["policies"]), "roles told apart"
    assert answer["cells"] == []
    assert {grant["role"] for grant in answer["grants"]} == {READER, WRITER}


def test_a_refused_cell_says_why_and_whom_to_ask(served: ServedAccounts) -> None:
    answer = _asked(_as(served, "ada"), action="write", kind="diagram")

    [write] = answer["decisions"]
    assert (write["action"], write["permitted"], write["reason"]) == ("write", False, "not_permitted")
    asked = {person["login"]: person["system_administrator"] for person in answer["administered_by"]}
    assert asked.get("erin") is False and asked.get("olga") is True
    assert "ada" not in asked and "ben" not in asked


def test_without_a_kind_the_answer_is_the_grid_of_the_place(served: ServedAccounts) -> None:
    whole = _asked(_as(served, "ada"))
    space = _asked(_as(served, "ada"), space=_SPACE)

    assert whole["decisions"] == []
    assert {cell["space"] for cell in whole["cells"]} >= {None, _SPACE}
    assert all(cell["repository"] == ENGAGEMENT for cell in whole["cells"])
    assert space["cells"] and all(cell["space"] == _SPACE and cell["read"] and cell["write"] for cell in space["cells"])
    assert all(cell["read"] and not cell["write"] for cell in whole["cells"] if cell["space"] is None)


def test_the_grid_and_a_cell_agree(served: ServedAccounts) -> None:
    ada = _as(served, "ada")
    grid = _asked(ada)["cells"]

    for cell in grid:
        decided = _decisions(_asked(ada, kind=cell["kind"], **({"space": cell["space"]} if cell["space"] else {})))
        assert (decided["read"]["permitted"], decided["write"]["permitted"]) == (cell["read"], cell["write"]), cell


def test_who_administers_the_place_asks_about_someone_else_and_nobody_else_may(served: ServedAccounts) -> None:
    ada = _id(served, "ada")

    about_ada = _asked(_as(served, "erin"), space=_SPACE, kind="diagram", subject=ada)
    by_ben = _as(served, "ben").get(_WHY, params={"subject": ada, "kind": "diagram"})
    unknown = _as(served, "erin").get(_WHY, params={"subject": "usr_" + "0" * 32})

    assert about_ada["subject"]["login"] == "ada" and _decisions(about_ada)["write"]["permitted"]
    assert by_ben.status_code == 403
    assert unknown.status_code == 404


def test_a_token_is_answered_under_its_own_ceiling(served: ServedAccounts) -> None:
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}))
    text = mint_token(served.identity, _id(served, "ada"), name="reader", scope=scope, now=epoch_seconds()).text

    asked = {"space": _SPACE, "kind": "diagram", "action": "write"}
    answer = served.client().get(_WHY, params=asked, headers={"Authorization": f"Bearer {text}"})

    assert answer.status_code == 200, answer.text
    [write] = answer.json()["decisions"]
    assert (write["permitted"], write["reason"]) == (False, "token_scope")


def test_another_engagement_is_asked_at_its_own_address(served: ServedAccounts) -> None:
    assert _as(served, "ada").get(_WHY, params={"engagement": "ENG-OTHER"}).status_code == 422
