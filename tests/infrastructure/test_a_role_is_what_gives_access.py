"""Roles under the policy engine, over the served application
(acceptance 1.4, 1.9, 3.3, 3.4, 3.4b, 3.4c; C6, SC26, SC29).

Old behaviour (stage 1): any account read and wrote the engagement. Before that: there were no accounts.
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
from src.domain.clock import epoch_seconds, frozen_now
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ENTITIES = "/api/entities"


def _session(served: ServedAccounts, login: str, *, role: str | None, owner: bool = False) -> tuple[Any, str]:
    made = account(served.identity, login, role=role, owner=owner)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made.id


def _reason(response: Any) -> str:
    assert response.status_code == 403, (response.status_code, response.text)
    return str(response.json()["detail"]["details"]["reason_code"])


def _let_through(response: Any) -> bool:
    return not (response.status_code == 403 and "not_permitted" in response.text) and response.status_code != 401


class TestWithoutARole:
    def test_an_account_reads_nothing_of_the_engagement_and_writes_nothing(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=None)

        assert _reason(browser.get(_ENTITIES)) == "not_permitted"
        assert _reason(browser.post(_ENTITIES, json={}, headers=served.page_headers)) == "not_permitted"

    def test_it_still_reads_the_products_own_catalogues_and_manages_itself(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=None)

        assert browser.get("/api/modules").status_code == 200
        assert browser.get("/api/access/tokens").status_code == 200
        assert browser.post("/api/access/tokens", json={"name": "x"}, headers=served.page_headers).status_code == 201
        assert browser.delete("/api/access/session", headers=served.page_headers).status_code == 204


class TestTheThreeRoles:
    def test_a_reader_reads_and_does_not_write(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=READER)

        assert _let_through(browser.get(_ENTITIES))
        assert _reason(browser.post(_ENTITIES, json={}, headers=served.page_headers)) == "not_permitted"

    def test_a_reader_cannot_submit_or_promote(self, tmp_path: Path) -> None:
        """Acceptance 1.9: a principal without the grant cannot submit."""
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=READER)

        for path in (
            "/api/sync/enterprise/submit", "/api/sync/enterprise/withdraw", "/api/sync/enterprise/save",
            "/api/sync/engagement/save", "/api/changes/submit", "/api/promote/execute",
        ):
            assert _reason(browser.post(path, json={}, headers=served.page_headers)) == "not_permitted", path

    def test_a_writer_writes_and_does_not_administer(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=WRITER)

        assert _let_through(browser.post(_ENTITIES, json={}, headers=served.page_headers))
        assert _reason(browser.post("/api/viewpoints", json={}, headers=served.page_headers)) == "not_permitted"

    def test_an_admin_administers_the_engagement_and_not_the_deployment(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, _ = _session(served, "ada", role=ADMIN)

        assert _let_through(browser.post("/api/viewpoints", json={}, headers=served.page_headers))
        assert _reason(browser.get("/admin/api/access/accounts")) == "not_permitted"
        assert _reason(browser.get("/admin/api/access/tokens")) == "not_permitted"


class TestTakingARoleAwayNarrowsAtTheNextRequest:
    def test_the_session_and_the_token_are_both_narrowed(self, tmp_path: Path) -> None:
        """Acceptance 1.4: removing the user's role narrows the token at the next request."""
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, owner=True)
        browser, ada_id = _session(served, "ada", role=WRITER)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, ada_id, name="agent", scope=scope, now=epoch_seconds())  # type: ignore[arg-type]
        bearer = {"Authorization": f"Bearer {token.text}"}
        assert _let_through(browser.post(_ENTITIES, json={}, headers=served.page_headers))
        assert _let_through(served.client().post(_ENTITIES, json={}, headers=bearer))

        removed = owner.delete(
            f"/admin/api/access/engagement-roles/account/{ada_id}/writer", headers=served.page_headers,
        )

        assert removed.status_code == 204
        assert _reason(browser.post(_ENTITIES, json={}, headers=served.page_headers)) == "not_permitted"
        assert _reason(served.client().post(_ENTITIES, json={}, headers=bearer)) == "not_permitted"
        assert _reason(served.client().get(_ENTITIES, headers=bearer)) == "not_permitted"

    def test_a_token_never_reaches_more_than_its_owner_does(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        _browser, ada_id = _session(served, "ada", role=READER)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, ada_id, name="agent", scope=scope, now=epoch_seconds())  # type: ignore[arg-type]

        refused = served.client().post(_ENTITIES, json={}, headers={"Authorization": f"Bearer {token.text}"})

        assert _reason(refused) == "not_permitted", "the token asks for write; its owner only reads"


class TestAnAssignmentThatEnds:
    def test_it_stops_holding_at_its_end_without_anything_being_written(self, tmp_path: Path) -> None:
        """Acceptance 3.4c, 3.7 (a): expiry is time, not a write."""
        served = serving_accounts(tmp_path)
        auditor = account(served.identity, "auditor", role=None, now=NOW)
        grant = Grant("account", auditor.id, READER, GrantScope(ENGAGEMENT), expires_at=NOW + 100)
        assign_role(served.identity, grant, actor="test", now=NOW)
        browser = served.client()
        with frozen_now(NOW):
            served.log_in(browser, "auditor")
        with served.identity.store.reading() as view:
            generation = view.meta().generation

        with frozen_now(NOW + 99):
            assert _let_through(browser.get(_ENTITIES))
        with frozen_now(NOW + 100):
            assert _reason(browser.get(_ENTITIES)) == "not_permitted"

        with served.identity.store.reading() as view:
            assert view.meta().generation == generation, "nothing was written in between"

    def test_an_end_is_given_through_the_route(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, owner=True)
        auditor = account(served.identity, "auditor", role=None)
        ends = epoch_seconds() + 3600

        given = owner.put(
            f"/admin/api/access/engagement-roles/account/{auditor.id}/reader?expires_at={ends}",
            headers=served.page_headers,
        )
        held = owner.get(f"/admin/api/access/accounts/{auditor.id}/grants").json()

        assert given.status_code == 204
        assert held["direct"] == [{
            "subject_kind": "account", "subject_id": auditor.id, "role": "reader", "engagement": ENGAGEMENT,
            "space": None, "expires_at": ends,
        }]


class TestWhoMayGiveRoles:
    """Acceptance 3.4: engagement admins assign roles on their engagement; the deployment is the owners'."""

    def test_an_engagement_admin_gives_and_takes_roles_on_the_engagement(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)
        grace = account(served.identity, "grace", role=None)
        colleague = served.client()
        served.log_in(colleague, "grace")
        address = f"/admin/api/access/engagement-roles/account/{grace.id}/reader"

        assert _reason(colleague.get(_ENTITIES)) == "not_permitted"
        assert admin.put(address, headers=served.page_headers).status_code == 204
        assert _let_through(colleague.get(_ENTITIES))
        assert admin.delete(address, headers=served.page_headers).status_code == 204
        assert _reason(colleague.get(_ENTITIES)) == "not_permitted"

    def test_an_engagement_admin_gives_no_role_on_the_deployment(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, admin_id = _session(served, "admin", role=ADMIN)

        refused = admin.put(
            f"/admin/api/access/deployment-roles/account/{admin_id}/admin", headers=served.page_headers,
        )

        assert _reason(refused) == "not_permitted"

    def test_a_writer_gives_no_role_at_all(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, ada_id = _session(served, "ada", role=WRITER)

        refused = browser.put(
            f"/admin/api/access/engagement-roles/account/{ada_id}/admin", headers=served.page_headers,
        )

        assert _reason(refused) == "not_permitted"

    def test_a_token_gives_no_role_even_for_an_owner(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = account(served.identity, "owner", owner=True)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, owner.id, name="agent", scope=scope, now=epoch_seconds())

        refused = served.client().put(
            f"/admin/api/access/engagement-roles/account/{owner.id}/admin",
            headers={"Authorization": f"Bearer {token.text}"},
        )

        assert _reason(refused) == "token_never_administers"

    def test_an_unknown_role_and_an_unknown_subject_are_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, owner_id = _session(served, "owner", role=None, owner=True)

        no_role = owner.put(
            f"/admin/api/access/engagement-roles/account/{owner_id}/superuser", headers=served.page_headers,
        )
        nobody = owner.put("/admin/api/access/engagement-roles/account/usr_nobody/reader", headers=served.page_headers)

        assert (no_role.status_code, nobody.status_code) == (422, 404)

    def test_a_group_of_another_engagement_holds_no_role_here(self, tmp_path: Path) -> None:
        """Acceptance 3.4b: an engagement group is grantable only inside its engagement."""
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, owner=True)
        theirs = create_group(served.identity, name="b-team", scope="engagement", engagement="ENG-B")
        ours = create_group(served.identity, name="a-team", scope="engagement", engagement=ENGAGEMENT)

        refused = owner.put(
            f"/admin/api/access/engagement-roles/group/{theirs.id}/reader", headers=served.page_headers,
        )
        given = owner.put(f"/admin/api/access/engagement-roles/group/{ours.id}/reader", headers=served.page_headers)
        on_everything = owner.put(
            f"/admin/api/access/deployment-roles/group/{ours.id}/reader", headers=served.page_headers,
        )

        assert (refused.status_code, given.status_code, on_everything.status_code) == (422, 204, 422)


class TestARoleThroughAGroup:
    def test_a_member_holds_what_the_group_holds(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, ada_id = _session(served, "ada", role=None)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
        assign_role(
            served.identity, Grant("group", team.id, WRITER, GrantScope(ENGAGEMENT)), actor="test", now=epoch_seconds(),
        )
        assert _reason(browser.get(_ENTITIES)) == "not_permitted"

        add_member(served.identity, team.id, ada_id, now=epoch_seconds())  # type: ignore[arg-type]

        assert _let_through(browser.post(_ENTITIES, json={}, headers=served.page_headers))


class TestEverythingAnAccountHolds:
    def test_one_answer_lists_roles_groups_and_tokens_with_their_scope(self, tmp_path: Path) -> None:
        """Acceptance 3.4c (SC29): the list shows a token with assurance scope."""
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, owner=True)
        ada = account(served.identity, "ada", role=READER)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
        assign_role(
            served.identity, Grant("group", team.id, WRITER, GrantScope(ENGAGEMENT)), actor="test", now=epoch_seconds(),
        )
        add_member(served.identity, team.id, ada.id, now=epoch_seconds())
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), assurance=True)
        token = mint_token(served.identity, ada.id, name="assurance reader", scope=scope, now=epoch_seconds())

        held = owner.get(f"/admin/api/access/accounts/{ada.id}/grants").json()

        assert held["system_owner"] is False
        assert [grant["role"] for grant in held["direct"]] == ["reader"]
        assert [(grant["subject_id"], grant["role"]) for grant in held["through_groups"]] == [(team.id, "writer")]
        assert held["groups"] == [team.id]
        (listed,) = held["tokens"]
        assert (listed["id"], listed["name"]) == (token.record.id, "assurance reader")
        assert listed["scope"]["assurance"] is True
        assert listed["expires_at"] == token.record.expires_at

    def test_only_an_owner_reads_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin, admin_id = _session(served, "admin", role=ADMIN)

        assert _reason(admin.get(f"/admin/api/access/accounts/{admin_id}/grants")) == "not_permitted"


class TestAnOwnersForbidOverTheServedApplication:
    _FORBID = '''
    @id("nobody-writes-diagrams")
    forbid(principal, action in Action::"write", resource)
    when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
    '''

    @pytest.mark.parametrize("who", ["writer", "owner"])
    def test_it_overrides_an_assignments_permit_and_binds_owners_too(self, tmp_path: Path, who: str) -> None:
        served = serving_accounts(tmp_path, deployment_policies=self._FORBID)
        browser, _ = _session(served, who, role=WRITER, owner=who == "owner")

        refused = browser.put("/api/diagrams/ARC@1.x", json={}, headers=served.page_headers)

        assert _reason(refused) == "not_permitted"
        assert _let_through(browser.post(_ENTITIES, json={}, headers=served.page_headers))
