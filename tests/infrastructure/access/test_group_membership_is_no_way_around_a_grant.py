"""A group belongs to one place, and that settles who changes it and who gives it a role. [3.4b; C9, SC26]

Putting an account into a group gives it everything the group holds. So a group's members are chosen by
the administrators of the place it belongs to — the deployment, or one engagement — and by nobody else;
and a role outside that place is given to it only by someone who administers both, who thereby accepts
that those administrators decide who holds it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import Grant
from src.application.identity.accounts import create_group
from src.application.identity.records import Account, RoleAssignment
from src.application.identity.system_administrators import groups_of
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_GROUPS = "/admin/api/access/groups"


def _session(
    served: ServedAccounts, login: str, *, role: str | None, administrator: bool = False,
) -> tuple[Any, Account]:
    made = account(served.identity, login, role=role, administrator=administrator)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made


def _member(browser: Any, served: ServedAccounts, group_id: str, account_id: str, method: str = "put") -> Any:
    return getattr(browser, method)(f"{_GROUPS}/{group_id}/members/{account_id}", headers=served.page_headers)


def _in(served: ServedAccounts, who: Account) -> frozenset[str]:
    with served.identity.store.reading() as view:
        return groups_of(view, who.id, NOW)


def _reason(response: Any) -> str:
    return str(response.json()["detail"]["details"]["reason_code"])


class TestAnEngagementAdminAndTheirOwnGroups:
    def test_they_create_a_group_of_the_engagement_and_put_a_colleague_in_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        _, ada = _session(served, "ada", role=None)

        created = admin.post(_GROUPS, json={"name": "modellers"}, headers=served.page_headers)
        added = _member(admin, served, created.json()["id"], ada.id)

        assert (created.status_code, added.status_code) == (201, 204)
        assert created.json()["scope"] == "engagement" and created.json()["engagement"] == ENGAGEMENT
        assert _in(served, ada) == {created.json()["id"]}

    def test_the_colleague_then_holds_what_the_group_is_given_and_loses_it_when_taken_out(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        colleague, ada = _session(served, "ada", role=None)
        group_id = admin.post(_GROUPS, json={"name": "modellers"}, headers=served.page_headers).json()["id"]
        admin.put(f"/admin/api/access/engagement-roles/group/{group_id}/{READER}", headers=served.page_headers)
        _member(admin, served, group_id, ada.id)
        while_in = colleague.get("/api/entities").status_code

        removed = _member(admin, served, group_id, ada.id, "delete")

        assert while_in != 403
        assert removed.status_code == 204
        assert colleague.get("/api/entities").status_code == 403

    def test_they_cannot_create_a_deployment_group(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)

        refused = admin.post(_GROUPS, json={"name": "everyone", "scope": "deployment"}, headers=served.page_headers)

        assert (refused.status_code, _reason(refused)) == (403, "group_authority")

    def test_a_writer_changes_no_group_at_all(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        writer, ada = _session(served, "ada", role=WRITER)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)

        assert _member(writer, served, team.id, ada.id).status_code == 403
        assert writer.get(_GROUPS).status_code == 403


class TestMembershipIsNoWayAroundAGrant:
    def test_an_engagement_admin_cannot_add_themself_to_a_deployment_group(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, admin_account = _session(served, "admin", role=ADMIN)
        everywhere = create_group(served.identity, name="platform", scope="deployment")
        with served.identity.store.writing() as change:
            change.put_assignment(
                RoleAssignment("group", everywhere.id, WRITER, DEPLOYMENT_SCOPE.text), actor="t", at=NOW,
            )

        refused = _member(admin, served, everywhere.id, admin_account.id)

        assert refused.status_code == 403
        assert _in(served, admin_account) == frozenset()

    def test_nor_anybody_else_to_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        _, ada = _session(served, "ada", role=None)
        everywhere = create_group(served.identity, name="platform", scope="deployment")

        refused = _member(admin, served, everywhere.id, ada.id)

        assert (refused.status_code, _reason(refused)) == (403, "group_authority")

    def test_a_group_of_another_engagement_is_not_given_a_role_here_by_this_engagements_admin_alone(
        self, tmp_path: Path,
    ) -> None:
        """Whoever gives a group a role hands its administrators the say over who holds that role. So
        it takes someone who administers both: here, and where the group belongs."""
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        theirs = create_group(served.identity, name="their-team", scope="engagement", engagement="ENG-B")
        address = f"/admin/api/access/engagement-roles/group/{theirs.id}/{READER}"

        refused = admin.put(address, headers=served.page_headers)

        assert (refused.status_code, _reason(refused)) == (403, "group_authority")
        with served.identity.store.reading() as view:
            assert [a for a in view.assignments() if a.subject_id == theirs.id] == []

    def test_a_system_administrator_administers_both_and_gives_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        system, _ = _session(served, "olga", role=None, administrator=True)
        theirs = create_group(served.identity, name="their-team", scope="engagement", engagement="ENG-B")

        given = system.put(
            f"/admin/api/access/engagement-roles/group/{theirs.id}/{READER}", headers=served.page_headers,
        )

        assert given.status_code == 204

    def test_a_group_of_this_engagement_stays_its_admins_to_change_whatever_it_was_given_elsewhere(
        self, tmp_path: Path,
    ) -> None:
        """The other half of the same rule: a role given elsewhere was given by someone who answers for
        that place too, knowing this engagement's administrators say who is in the group."""
        served = serving_accounts(tmp_path)
        admin, admin_account = _session(served, "admin", role=ADMIN)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
        with served.identity.store.writing() as change:
            change.put_assignment(
                RoleAssignment("group", team.id, WRITER, GrantScope("ENG-B").text), actor="t", at=NOW,
            )

        assert _member(admin, served, team.id, admin_account.id).status_code == 204

    def test_the_same_group_without_the_outside_grant_is_theirs_to_change(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, admin_account = _session(served, "admin", role=ADMIN)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)

        assert _member(admin, served, team.id, admin_account.id).status_code == 204

    def test_removing_someone_needs_the_same_authority_as_adding(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        _, ada = _session(served, "ada", role=None)
        everywhere = create_group(served.identity, name="platform", scope="deployment")
        from src.application.identity.accounts import add_member

        add_member(served.identity, everywhere.id, ada.id, now=NOW)

        assert _member(admin, served, everywhere.id, ada.id, "delete").status_code == 403
        assert _in(served, ada) == {everywhere.id}


class TestDeploymentGroupsAreTheOwners:
    def test_a_system_administrator_creates_one_and_puts_another_account_in_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        _, ada = _session(served, "ada", role=None)

        created = owner.post(_GROUPS, json={"name": "platform", "scope": "deployment"}, headers=served.page_headers)
        added = _member(owner, served, created.json()["id"], ada.id)

        assert (created.status_code, added.status_code) == (201, 204)

    def test_an_owner_may_join_one_themself_because_they_administer_all_it_holds(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, owner_account = _session(served, "owner", role=None, administrator=True)
        group_id = owner.post(
            _GROUPS, json={"name": "platform", "scope": "deployment"}, headers=served.page_headers,
        ).json()["id"]

        assert _member(owner, served, group_id, owner_account.id).status_code == 204

    def test_the_groups_are_listed_with_members_and_what_they_hold(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        _, ada = _session(served, "ada", role=None)
        group_id = owner.post(_GROUPS, json={"name": "modellers"}, headers=served.page_headers).json()["id"]
        owner.put(f"/admin/api/access/engagement-roles/group/{group_id}/{READER}", headers=served.page_headers)
        _member(owner, served, group_id, ada.id)
        create_group(served.identity, name="theirs", scope="engagement", engagement="ENG-B")

        listed = owner.get(_GROUPS).json()

        assert [item["name"] for item in listed["items"]] == ["modellers", "theirs"]
        group = listed["items"][0]
        assert (group["name"], group["members"]) == ("modellers", [{"account_id": ada.id, "expires_at": None}])
        assert group["holds_roles_on"] == [GrantScope(ENGAGEMENT).text]
        assert listed["next_cursor"] is None


def test_a_grant_is_what_these_tests_assume_a_role_on_a_group_is() -> None:
    assert Grant("group", "grp_1", READER, GrantScope(ENGAGEMENT)).link_id.startswith("grant:group:grp_1")


class TestTheRoleNoEngagementsGroupHolds:
    def test_system_administrator_is_not_given_to_a_group_an_engagements_admins_fill(self, tmp_path: Path) -> None:
        from src.application.access.grants import Grant
        from src.application.identity.context import IdentityRefused
        from src.application.identity.groups import group_role_rule
        from src.application.identity.records import SYSTEM_ADMINISTRATOR
        from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE

        served = serving_accounts(tmp_path)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
        platform = create_group(served.identity, name="platform", scope="deployment")
        rule = group_role_rule(lambda _view, _scope: True)

        with served.identity.store.reading() as view:
            rule(view, Grant("group", platform.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT_SCOPE))
            with pytest.raises(IdentityRefused) as refused:
                rule(view, Grant("group", team.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT_SCOPE))

        assert refused.value.code == "group_authority"
