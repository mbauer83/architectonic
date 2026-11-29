"""A group is renamed, and removed once it holds no role. [G13]

Two things name a group that do not follow a change of it. The settings place accounts that come through
the identity provider in a local group by its *name*, so a renamed group would silently stop being
entered and the next group given the old name would be entered instead. And its roles are what its
members hold, so removing it with roles on it would take access from all of them in one step nobody saw.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.identity_provider import TestProvider

_GROUPS = "/admin/api/access/groups"


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _made(served: ServedAccounts, browser: Any, name: str, scope: str = "engagement") -> str:
    made = browser.post(_GROUPS, json={"name": name, "scope": scope}, headers=served.page_headers)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def _names(browser: Any) -> dict[str, str]:
    return {group["id"]: group["name"] for group in browser.get(_GROUPS).json()["items"]}


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


class TestRenaming:
    def test_gives_the_group_another_name_and_leaves_who_is_in_it(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)
        ben = account(served.identity, "ben", role=None)
        team = _made(served, erin, "team")
        assert erin.put(f"{_GROUPS}/{team}/members/{ben.id}", headers=served.page_headers).status_code == 204

        renamed = erin.patch(f"{_GROUPS}/{team}", json={"name": "  platform team "}, headers=served.page_headers)

        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["name"] == "platform team"
        assert [member["account_id"] for member in renamed.json()["members"]] == [ben.id]
        assert _names(erin)[team] == "platform team"

    def test_is_refused_for_a_name_another_group_there_has(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)
        team, _other = _made(served, erin, "team"), _made(served, erin, "reviewers")

        refused = erin.patch(f"{_GROUPS}/{team}", json={"name": "reviewers"}, headers=served.page_headers)

        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "name"
        assert _names(erin)[team] == "team"

    def test_of_a_group_that_is_not_there_is_not_found(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)

        assert erin.patch(f"{_GROUPS}/grp_none", json={"name": "x"}, headers=served.page_headers).status_code == 404
        assert erin.delete(f"{_GROUPS}/grp_none", headers=served.page_headers).status_code == 404


class TestRemoving:
    def test_removes_a_group_that_holds_no_role_and_who_is_in_it(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)
        ben = account(served.identity, "ben", role=None)
        team = _made(served, erin, "team")
        assert erin.put(f"{_GROUPS}/{team}/members/{ben.id}", headers=served.page_headers).status_code == 204

        removed = erin.delete(f"{_GROUPS}/{team}", headers=served.page_headers)

        assert removed.status_code == 204, removed.text
        assert team not in _names(erin)
        assert _made(served, erin, "team") != team, "and its name is free again"

    def test_is_refused_while_the_group_holds_a_role_and_nothing_is_lost(self, served: ServedAccounts) -> None:
        erin = _as(served, "erin", role=ADMIN)
        ben = account(served.identity, "ben", role=None)
        team = _made(served, erin, "team")
        page = served.page_headers
        assert erin.put(f"{_GROUPS}/{team}/members/{ben.id}", headers=page).status_code == 204
        assert erin.put(f"/admin/api/access/engagement-roles/group/{team}/{WRITER}", headers=page).status_code == 204

        refused = erin.delete(f"{_GROUPS}/{team}", headers=page)

        assert refused.status_code == 409, refused.text
        assert "1 role" in refused.json()["detail"]["message"]
        [still] = [group for group in erin.get(_GROUPS).json()["items"] if group["id"] == team]
        assert [member["account_id"] for member in still["members"]] == [ben.id] and still["holds_roles_on"]

        assert erin.delete(f"/admin/api/access/engagement-roles/group/{team}/{WRITER}", headers=page).status_code == 204
        assert erin.delete(f"{_GROUPS}/{team}", headers=page).status_code == 204


class TestWhoMay:
    @pytest.mark.parametrize("role", [WRITER, READER])
    def test_who_does_not_administer_changes_no_group(self, served: ServedAccounts, role: str) -> None:
        erin = _as(served, "erin", role=ADMIN)
        team = _made(served, erin, "team")
        wes = _as(served, "wes", role=role)

        assert wes.patch(f"{_GROUPS}/{team}", json={"name": "mine"}, headers=served.page_headers).status_code == 403
        assert wes.delete(f"{_GROUPS}/{team}", headers=served.page_headers).status_code == 403
        assert _names(erin)[team] == "team"

    def test_an_admin_of_the_engagement_changes_no_group_of_the_deployment(self, served: ServedAccounts) -> None:
        olga = _as(served, "olga", administrator=True, role=None)
        everyone = _made(served, olga, "everyone", scope="deployment")
        erin = _as(served, "erin", role=ADMIN)

        assert erin.patch(f"{_GROUPS}/{everyone}", json={"name": "x"}, headers=served.page_headers).status_code == 403
        assert erin.delete(f"{_GROUPS}/{everyone}", headers=served.page_headers).status_code == 403
        assert _names(olga)[everyone] == "everyone"
        assert olga.delete(f"{_GROUPS}/{everyone}", headers=served.page_headers).status_code == 204


class TestAGroupTheSettingsPlaceProviderAccountsIn:
    """`auth.oidc_group_mapping` finds the local group by its name."""

    @pytest.fixture
    def mapped(self, tmp_path: Path) -> ServedAccounts:
        return serving_accounts(tmp_path, provider=TestProvider(), oidc_group_mapping={"idp-architects": "architects"})

    def test_is_neither_renamed_nor_removed(self, mapped: ServedAccounts) -> None:
        erin = _as(mapped, "erin", role=ADMIN)
        architects = _made(mapped, erin, "architects")

        renamed = erin.patch(f"{_GROUPS}/{architects}", json={"name": "designers"}, headers=mapped.page_headers)
        removed = erin.delete(f"{_GROUPS}/{architects}", headers=mapped.page_headers)

        assert renamed.status_code == removed.status_code == 409, (renamed.text, removed.text)
        assert "oidc_group_mapping" in renamed.json()["detail"]["message"]
        assert _names(erin)[architects] == "architects"

    def test_no_other_group_is_renamed_into_its_name(self, mapped: ServedAccounts) -> None:
        """Or the provider's claim would put its people into a group nobody chose them for."""
        erin = _as(mapped, "erin", role=ADMIN)
        team = _made(mapped, erin, "team")

        refused = erin.patch(f"{_GROUPS}/{team}", json={"name": "architects"}, headers=mapped.page_headers)

        assert refused.status_code == 422, refused.text
        assert _names(erin)[team] == "team"
