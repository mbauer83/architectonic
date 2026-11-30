"""Spaces are made and changed over the administration surface, by those who administer the deployment.
[4.1, 4.2; G20]
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import GrantScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_SPACES = "/admin/api/spaces"
_PAYMENTS = {"engagement": ENGAGEMENT, "kind": "entity", "group": "payments"}
_WHOLE_OTHER = {"engagement": "ENG-B", "kind": None, "group": None}


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _create(browser: Any, served: ServedAccounts, **body: Any) -> Any:
    return browser.post(_SPACES, json=body, headers=served.page_headers)


class TestMakingAndListing:
    def test_a_space_is_made_with_what_it_holds_and_listed(self, served: ServedAccounts) -> None:
        owner = _as(served, "olga", administrator=True, role=None)

        made = _create(owner, served, name="money", description="Money in and out",
                       members=[_PAYMENTS, _WHOLE_OTHER])

        assert made.status_code == 201, made.text
        space = made.json()
        assert (space["name"], space["description"], space["roles_assigned"]) == ("money", "Money in and out", 0)
        assert space["members"] == [_WHOLE_OTHER, _PAYMENTS] or space["members"] == [_PAYMENTS, _WHOLE_OTHER]
        listed = owner.get(_SPACES).json()
        assert [item["name"] for item in listed["items"]] == ["money"] and listed["total"] == 1

    def test_a_group_held_by_another_space_is_refused_and_nothing_is_made(self, served: ServedAccounts) -> None:
        owner = _as(served, "olga", administrator=True, role=None)
        _create(owner, served, name="money", members=[_PAYMENTS])

        refused = _create(owner, served, name="other", members=[_PAYMENTS])

        assert refused.status_code == 409
        detail = refused.json()["detail"]
        assert "payments" in detail["message"] and "money" in detail["message"], "the space holding it is named"
        assert (detail["code"], detail["details"]) == ("space_member_placed", {
            "held": [{"engagement": ENGAGEMENT, "kind": "entity", "group": "payments", "space": "money"}],
        })
        assert owner.get(_SPACES).json()["total"] == 1

    @pytest.mark.parametrize("name", ["Money", "two words", "a/b"])
    def test_a_name_a_role_could_not_name_is_a_validation_error_on_the_name(
        self, served: ServedAccounts, name: str,
    ) -> None:
        refused = _create(_as(served, "olga", administrator=True, role=None), served, name=name)

        assert refused.status_code == 422
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "name"


class TestChangingAndRemoving:
    def _with_a_space(self, served: ServedAccounts) -> tuple[Any, str]:
        owner = _as(served, "olga", administrator=True, role=None)
        return owner, _create(owner, served, name="money", members=[_PAYMENTS]).json()["id"]

    def test_what_it_holds_is_replaced_and_its_description_changed(self, served: ServedAccounts) -> None:
        owner, space = self._with_a_space(served)

        changed = owner.patch(
            f"{_SPACES}/{space}", json={"description": "All of B", "members": [_WHOLE_OTHER]},
            headers=served.page_headers,
        )

        assert changed.status_code == 200, changed.text
        assert (changed.json()["description"], changed.json()["members"]) == ("All of B", [_WHOLE_OTHER])

    def test_one_that_roles_are_assigned_on_is_neither_renamed_nor_removed(self, served: ServedAccounts) -> None:
        owner, space = self._with_a_space(served)
        ada = account(served.identity, "ada", role=None)
        assign_role(served.identity, Grant("account", ada.id, READER, GrantScope(space="money")), actor="t", now=NOW)

        renamed = owner.patch(f"{_SPACES}/{space}", json={"name": "finance"}, headers=served.page_headers)
        removed = owner.delete(f"{_SPACES}/{space}", headers=served.page_headers)

        assert (renamed.status_code, removed.status_code) == (409, 409)
        assert owner.get(_SPACES).json()["items"][0]["roles_assigned"] == 1

    def test_one_no_role_names_is_removed(self, served: ServedAccounts) -> None:
        owner, space = self._with_a_space(served)

        assert owner.delete(f"{_SPACES}/{space}", headers=served.page_headers).status_code == 204
        assert owner.get(_SPACES).json()["total"] == 0
        assert owner.delete(f"{_SPACES}/{space}", headers=served.page_headers).status_code == 404


class TestWhoMay:
    def test_an_administrator_of_one_engagement_does_not_keep_the_deployments_spaces(
        self, served: ServedAccounts,
    ) -> None:
        admin = _as(served, "adele", role=ADMIN)

        assert admin.get(_SPACES).status_code == 403
        assert _create(admin, served, name="money").status_code == 403

    def test_a_token_does_not_either_whoever_holds_it(self, served: ServedAccounts) -> None:
        from src.application.identity.tokens import mint_token
        from src.domain.identity.token_scope import TokenScope

        olga = account(served.identity, "olga", administrator=True, role=None)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, olga.id, name="agent", scope=scope, now=NOW).text

        refused = served.client().get(_SPACES, headers={"Authorization": f"Bearer {token}"})

        assert refused.status_code == 403
