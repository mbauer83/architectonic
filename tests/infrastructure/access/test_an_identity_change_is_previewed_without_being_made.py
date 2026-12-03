"""What a change of identity would change in everyone's access, worked out without making it. [G12]

The preview runs the very use case that would make the change, in a transaction that is rolled back.
So these hold it to both halves of that: it says what the change would do, and afterwards nothing has
been done — not in the store, not in the revocation journal, not to a session.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER, WRITER
from src.application.access.grants import Grant, current_grants
from src.application.access.identity_change_preview import IdentityChangePreview, preview_of
from src.application.identity.accounts import disable_account
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.roles import assign_role, remove_role
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import PrincipalId
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ON_THE_ENGAGEMENT = GrantScope(ENGAGEMENT)


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _previewed(served: ServedAccounts, make: Any, named: str = "a change") -> IdentityChangePreview:
    return preview_of(
        served.identity, make, named=named, engine=served.access.authorizer, cells=served.access.grid(), now=NOW,
    )


def _state(served: ServedAccounts) -> tuple[Any, ...]:
    """Everything a change that was made would have moved."""
    with served.identity.store.reading() as view:
        return (
            view.meta().generation, current_grants(view, NOW), tuple(account.state for account in view.accounts()),
            len(served.identity.journal.entries()),
        )


def _of(changes: Any, who: str) -> set[tuple[str, str]]:
    return {(change.cell.kind, change.action) for change in changes if change.subject == who}


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
def test_taking_a_role_away_shows_what_its_holder_would_lose_and_takes_nothing(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=READER)
    before = _state(served)
    the_role = Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT)

    shown = _previewed(served, lambda identity: remove_role(identity, the_role, actor="t", now=NOW))

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("entity", "read") in _of(shown.lost, ada.id)
    assert not shown.gained and not _of(shown.lost, ben.id), "nobody else is touched"
    assert _state(served) == before


def test_giving_a_role_shows_what_would_be_gained(served: ServedAccounts) -> None:
    ben = account(served.identity, "ben", role=READER)
    before = _state(served)
    wider = Grant("account", ben.id, WRITER, _ON_THE_ENGAGEMENT)

    shown = _previewed(served, lambda identity: assign_role(identity, wider, actor="t", now=NOW))

    assert ("entity", "write") in _of(shown.gained, ben.id) and not shown.lost
    assert ("entity", "read") not in _of(shown.gained, ben.id), "what was held already is not gained"
    assert _state(served) == before


def test_disabling_an_account_shows_everything_lost_and_ends_nothing(served: ServedAccounts) -> None:
    """Disabling ends sessions, revokes tokens and writes the revocation journal. None of it happens."""
    ada = account(served.identity, "ada", role=WRITER)
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200
    before = _state(served)

    shown = _previewed(served, lambda identity: disable_account(identity, ada.id, now=NOW))

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("diagram", "read") in _of(shown.lost, ada.id)
    assert _state(served) == before, "the store and the journal are as they were"
    assert browser.get("/api/access/me").json()["authenticated"], "and her session is still good"


def test_a_change_made_of_several_is_previewed_as_one(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=None)
    before = _state(served)

    def both(identity: Identity) -> None:
        remove_role(identity, Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)
        assign_role(identity, Grant("account", ben.id, READER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)

    shown = _previewed(served, both)

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("entity", "read") in _of(shown.gained, ben.id)
    assert _state(served) == before


def test_a_change_that_would_be_refused_is_refused_and_changes_nothing(served: ServedAccounts) -> None:
    before = _state(served)

    with pytest.raises(IdentityRefused):
        _previewed(served, lambda identity: disable_account(identity, PrincipalId("usr_nobody"), now=NOW))

    assert _state(served) == before


def test_the_digest_names_this_outcome_of_this_change(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    the_role = Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT)

    def take(identity: Identity) -> object:
        return remove_role(identity, the_role, actor="t", now=NOW)

    first, again = _previewed(served, take, "take writer from ada"), _previewed(served, take, "take writer from ada")
    as_another_change = _previewed(served, take, "disable ada")
    assign_role(served.identity, Grant("account", ada.id, READER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)
    once_she_also_reads = _previewed(served, take, "take writer from ada")

    assert first.digest == again.digest, "asked twice of the same state, it is the same"
    assert as_another_change.digest != first.digest, "another change that moves the same access is another"
    assert once_she_also_reads.digest != first.digest, "and so is the same change once it would do less"


class TestOnTheRoutesThatGiveAndTakeRoles:
    """`preview=true` on the change itself: the same address, the same decision, the same refusals."""

    @staticmethod
    def _administrator(served: ServedAccounts) -> Any:
        account(served.identity, "olga", administrator=True, role=None)
        browser = served.client()
        assert served.log_in(browser, "olga").status_code == 200
        return browser

    def test_taking_a_role_is_answered_with_what_would_be_lost_and_the_role_stays(self, served: ServedAccounts) -> None:
        olga = self._administrator(served)
        ada = account(served.identity, "ada", role=WRITER)
        address = f"/admin/api/access/engagement-roles/account/{ada.id}/{WRITER}"
        before = _state(served)

        shown = olga.delete(address, params={"preview": "true"}, headers=served.page_headers)

        assert shown.status_code == 200, shown.text
        lost = {(entry["subject"], entry["kind"], entry["action"]) for entry in shown.json()["lost"]}
        assert (ada.id, "entity", "write") in lost and shown.json()["lost_total"] == len(shown.json()["lost"])
        assert shown.json()["gained"] == [] and shown.json()["digest"]
        assert _state(served) == before

        assert olga.delete(address, headers=served.page_headers).status_code == 204
        assert _state(served) != before, "asked without it, the change is made"

    def test_giving_a_role_is_answered_with_what_would_be_gained(self, served: ServedAccounts) -> None:
        olga = self._administrator(served)
        ben = account(served.identity, "ben", role=None)
        before = _state(served)

        shown = olga.put(
            f"/admin/api/access/deployment-roles/account/{ben.id}/{READER}", params={"preview": "true"},
            headers=served.page_headers,
        )

        assert shown.status_code == 200, shown.text
        assert {(entry["subject"], entry["action"]) for entry in shown.json()["gained"]} == {(ben.id, "read")}
        assert _state(served) == before

    def test_a_preview_is_refused_as_the_change_would_be(self, served: ServedAccounts) -> None:
        olga = self._administrator(served)
        ada = account(served.identity, "ada", role=WRITER)
        wes = served.client()
        assert served.log_in(wes, "ada").status_code == 200
        asked = {"preview": "true"}

        not_held = olga.delete(
            f"/admin/api/access/engagement-roles/account/{ada.id}/{READER}", params=asked, headers=served.page_headers,
        )
        no_such_role = olga.put(
            f"/admin/api/access/engagement-roles/account/{ada.id}/emperor", params=asked, headers=served.page_headers,
        )
        not_theirs = wes.delete(
            f"/admin/api/access/engagement-roles/account/{ada.id}/{WRITER}", params=asked, headers=served.page_headers,
        )

        assert (not_held.status_code, no_such_role.status_code, not_theirs.status_code) == (404, 422, 403)


class TestOnGroups:
    """A group's members hold what it holds: who is in it, and whether it exists, moves their access."""

    @pytest.fixture
    def team(self, served: ServedAccounts) -> tuple[Any, str, str, str]:
        """An administrator, and a group that writes the engagement with one member."""
        account(served.identity, "olga", administrator=True, role=None)
        olga = served.client()
        assert served.log_in(olga, "olga").status_code == 200
        ben = account(served.identity, "ben", role=None)
        page = served.page_headers
        made = olga.post("/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=page)
        group = str(made.json()["id"])
        assert olga.put(f"/admin/api/access/groups/{group}/members/{ben.id}", headers=page).status_code == 204
        given = olga.put(f"/admin/api/access/engagement-roles/group/{group}/{WRITER}", headers=page)
        assert given.status_code == 204, given.text
        return olga, group, ben.id, f"/admin/api/access/groups/{group}"

    def test_putting_someone_in_shows_what_they_would_gain(
        self, served: ServedAccounts, team: tuple[Any, str, str, str],
    ) -> None:
        olga, _group, _ben, address = team
        cy = account(served.identity, "cy", role=None)
        before = _state(served)

        shown = olga.put(f"{address}/members/{cy.id}", params={"preview": "true"}, headers=served.page_headers)

        assert shown.status_code == 200, shown.text
        assert (cy.id, "write") in {(entry["subject"], entry["action"]) for entry in shown.json()["gained"]}
        assert _state(served) == before

    def test_taking_someone_out_shows_what_they_would_lose(
        self, served: ServedAccounts, team: tuple[Any, str, str, str],
    ) -> None:
        olga, _group, ben, address = team
        before = _state(served)

        shown = olga.delete(f"{address}/members/{ben}", params={"preview": "true"}, headers=served.page_headers)

        assert shown.status_code == 200, shown.text
        assert {entry["subject"] for entry in shown.json()["lost"]} == {ben} and shown.json()["lost_total"] > 0
        assert _state(served) == before

    def test_a_group_that_holds_a_role_is_removed_with_it_once_the_preview_was_seen(
        self, served: ServedAccounts, team: tuple[Any, str, str, str],
    ) -> None:
        olga, group, ben, address = team
        page = served.page_headers
        before = _state(served)

        refused = olga.delete(address, headers=page)
        shown = olga.delete(address, params={"preview": "true"}, headers=page)

        assert refused.status_code == 409 and shown.status_code == 200, (refused.text, shown.text)
        assert {entry["subject"] for entry in shown.json()["lost"]} == {ben}
        assert _state(served) == before, "neither the refusal nor the preview removed anything"

        removed = olga.delete(address, params={"expected_digest": shown.json()["digest"]}, headers=page)

        assert removed.status_code == 204, removed.text
        assert group not in {listed["id"] for listed in olga.get("/admin/api/access/groups").json()["items"]}
        with served.identity.store.reading() as view:
            maker = view.account_by_login("olga")
        olga_id = maker.id if maker is not None else None
        recorded = [(entry.kind, dict(entry.subject)) for entry in served.identity.journal.entries()]
        assert ("membership-removed", {"group": group, "account": ben, "by": olga_id}) in recorded, "and by whom"
        assert any(
            kind == "assignment-removed" and subject["subject_id"] == group and subject["role"] == WRITER
            for kind, subject in recorded
        ), "what its members held through it is revoked on the record, so a restored store does not bring it back"

    def test_it_is_not_removed_on_a_preview_that_no_longer_holds(
        self, served: ServedAccounts, team: tuple[Any, str, str, str],
    ) -> None:
        olga, group, _ben, address = team
        page = served.page_headers
        shown = olga.delete(address, params={"preview": "true"}, headers=page)
        cy = account(served.identity, "cy", role=None)
        assert olga.put(f"{address}/members/{cy.id}", headers=page).status_code == 204

        stale = olga.delete(address, params={"expected_digest": shown.json()["digest"]}, headers=page)

        assert stale.status_code == 409, stale.text
        assert group in {listed["id"] for listed in olga.get("/admin/api/access/groups").json()["items"]}

    def test_the_group_that_makes_the_only_system_administrator_is_not_removed(self, served: ServedAccounts) -> None:
        """Through a preview or with its digest: the deployment keeps a system administrator."""
        from src.application.identity.accounts import add_member, create_group  # noqa: PLC0415
        from src.application.identity.records import RoleAssignment  # noqa: PLC0415
        from src.application.identity.system_administrators import owner_assignment  # noqa: PLC0415

        rita = account(served.identity, "rita", role=None)
        owners = create_group(served.identity, name="owners", scope="deployment")
        add_member(served.identity, owners.id, rita.id, now=NOW)
        with served.identity.store.writing() as change:
            of_an_account = owner_assignment(rita.id)
            through_the_group = RoleAssignment("group", owners.id, of_an_account.role, of_an_account.resource, None)
            change.put_assignment(through_the_group, actor="t", at=NOW)
        browser = served.client()
        assert served.log_in(browser, "rita").status_code == 200
        address, page = f"/admin/api/access/groups/{owners.id}", served.page_headers

        shown = browser.delete(address, params={"preview": "true"}, headers=page)

        assert shown.status_code == 409, shown.text
        assert "system administrator" in shown.json()["detail"]["message"]


class TestOnAnAccount:
    @staticmethod
    def _olga(served: ServedAccounts) -> Any:
        account(served.identity, "olga", administrator=True, role=None)
        browser = served.client()
        assert served.log_in(browser, "olga").status_code == 200
        return browser

    def test_disabling_is_shown_as_what_she_would_lose_and_she_stays_logged_in(self, served: ServedAccounts) -> None:
        olga = self._olga(served)
        ada = account(served.identity, "ada", role=WRITER)
        adas = served.client()
        assert served.log_in(adas, "ada").status_code == 200
        address, page = f"/admin/api/access/accounts/{ada.id}", served.page_headers

        shown = olga.patch(address, json={"state": "disabled"}, params={"preview": "true"}, headers=page)

        assert shown.status_code == 200, shown.text
        answer = shown.json()
        assert answer["state"] == "active", "the account is answered as it is"
        assert {entry["subject"] for entry in answer["would_change"]["lost"]} == {ada.id}
        assert adas.get("/api/access/me").json()["authenticated"]

        made = olga.patch(address, json={"state": "disabled"}, headers=page)

        assert made.status_code == 200 and made.json()["state"] == "disabled" and made.json()["would_change"] is None
        assert not adas.get("/api/access/me").json()["authenticated"]

    def test_a_change_that_would_leave_no_system_administrator_is_refused_in_the_preview_too(
        self, served: ServedAccounts,
    ) -> None:
        olga = self._olga(served)
        me = olga.get("/api/access/me").json()["principal"]["id"]

        refused = olga.patch(
            f"/admin/api/access/accounts/{me}", json={"system_administrator": False}, params={"preview": "true"},
            headers=served.page_headers,
        )

        assert refused.status_code == 409, refused.text
