"""Who holds which role where, and which roles there are, read by those who administer the place — and
by everyone, the roles they hold themselves. [G6, G15, G16]

An admin of an engagement gives its roles, so they read its assignments and the roles they may name. They
do not read the assignments of the deployment as a whole or of another engagement: those are absent from
what they are shown, and a system administrator is shown all of them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, ROLES, WRITER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.application.identity.spaces import create_space
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_A_ROLE_OF_THE_DEPLOYMENT = '''
@id("role-reviewer")
permit(principal in ?principal, action in Action::"read", resource in ?resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''
_ASSIGNMENTS = "/admin/api/access/assignments"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path, deployment_policies=_A_ROLE_OF_THE_DEPLOYMENT)
    create_space(served.identity, name="front", actor="t")
    return served


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _given(served: ServedAccounts) -> dict[str, Any]:
    """Three accounts with a role each: on the engagement, on one of its spaces, on the whole deployment
    and on another engagement."""
    ada, ben, cy = (account(served.identity, login, role=None) for login in ("ada", "ben", "cy"))
    for grant in (
        Grant("account", ada.id, WRITER, GrantScope(ENGAGEMENT)),
        Grant("account", ben.id, READER, GrantScope(ENGAGEMENT, "front")),
        Grant("account", cy.id, READER, DEPLOYMENT_SCOPE),
        Grant("account", cy.id, WRITER, GrantScope("ENG-ELSEWHERE")),
    ):
        assign_role(served.identity, grant, actor="t", now=NOW)
    return {"ada": ada.id, "ben": ben.id, "cy": cy.id}


def _places(answer: Any) -> set[tuple[str, str | None, str | None]]:
    assert answer.status_code == 200, answer.text
    return {(row["subject_id"], row["engagement"], row["space"]) for row in answer.json()["items"]}


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
class TestAssignments:
    def test_an_admin_of_the_engagement_reads_its_own_and_its_spaces(self, served: ServedAccounts) -> None:
        who = _given(served)
        erin = _as(served, "erin", role=ADMIN)

        shown = _places(erin.get(_ASSIGNMENTS))

        assert {(who["ada"], ENGAGEMENT, None), (who["ben"], ENGAGEMENT, "front")} <= shown
        assert not [place for place in shown if place[1] != ENGAGEMENT], "none of the deployment's or another's"
        assert who["cy"] not in {subject for subject, _engagement, _space in shown}

    def test_a_system_administrator_reads_all_of_them(self, served: ServedAccounts) -> None:
        who = _given(served)
        olga = _as(served, "olga", administrator=True, role=None)

        shown = _places(olga.get(_ASSIGNMENTS))

        assert {
            (who["ada"], ENGAGEMENT, None), (who["ben"], ENGAGEMENT, "front"), (who["cy"], None, None),
            (who["cy"], "ENG-ELSEWHERE", None),
        } <= shown

    def test_they_are_narrowed_by_place_and_by_subject(self, served: ServedAccounts) -> None:
        who = _given(served)
        olga = _as(served, "olga", administrator=True, role=None)

        assert _places(olga.get(_ASSIGNMENTS, params={"space": "front"})) == {(who["ben"], ENGAGEMENT, "front")}
        of_cy = _places(olga.get(_ASSIGNMENTS, params={"subject": who["cy"]}))
        assert {subject for subject, *_ in of_cy} == {who["cy"]} and len(of_cy) == 2
        elsewhere = _places(olga.get(_ASSIGNMENTS, params={"engagement": "ENG-ELSEWHERE"}))
        assert elsewhere == {(who["cy"], "ENG-ELSEWHERE", None)}

    def test_an_assignment_that_has_ended_is_not_listed(self, served: ServedAccounts) -> None:
        dee = account(served.identity, "dee", role=None)
        long_ended = Grant("account", dee.id, READER, GrantScope(ENGAGEMENT), expires_at=1_000)
        assign_role(served.identity, long_ended, actor="t", now=100)
        olga = _as(served, "olga", administrator=True, role=None)

        assert dee.id not in {subject for subject, *_ in _places(olga.get(_ASSIGNMENTS))}

    @pytest.mark.parametrize("role", [WRITER, READER])
    def test_who_does_not_administer_reads_neither(self, served: ServedAccounts, role: str) -> None:
        _given(served)
        wes = _as(served, "wes", role=role)

        assert wes.get(_ASSIGNMENTS).status_code == 403
        assert wes.get("/admin/api/access/roles").status_code == 403


class TestRoles:
    def test_are_the_shipped_ones_and_those_the_deployment_defines(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)

        answer = erin.get("/admin/api/access/roles")

        assert answer.status_code == 200, answer.text
        shipped = {row["name"]: row["shipped"] for row in answer.json()["items"]}
        assert shipped == {**dict.fromkeys(ROLES, True), "reviewer": False}


class TestOnesOwnRoles:
    """What the mask follows from: anyone logged in is shown the roles they hold, and nobody else's."""

    def test_are_shown_with_the_state_of_the_caller(self, served: ServedAccounts) -> None:
        who = _given(served)
        olga, page = _as(served, "olga", administrator=True, role=None), served.page_headers
        made = olga.post("/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=page)
        assert made.status_code == 201, made.text
        team = made.json()["id"]
        assert olga.put(f"/admin/api/access/groups/{team}/members/{who['ben']}", headers=page).status_code == 204
        given = olga.put(f"/admin/api/access/engagement-roles/group/{team}/{WRITER}", headers=page)
        assert given.status_code == 204, given.text
        ben = served.client()
        assert served.log_in(ben, "ben").status_code == 200

        grants = ben.get("/api/access/me").json()["grants"]

        assert [(held["role"], held["engagement"], held["space"]) for held in grants["direct"]] == [
            (READER, ENGAGEMENT, "front"),
        ]
        assert [(held["subject_kind"], held["subject_id"], held["role"]) for held in grants["through_groups"]] == [
            ("group", team, WRITER),
        ]
        assert who["ada"] not in str(grants) and who["cy"] not in str(grants)

    def test_are_null_until_the_caller_is_known(self, served: ServedAccounts) -> None:
        assert served.client().get("/api/access/me").json()["grants"] is None
