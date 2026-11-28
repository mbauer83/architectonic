"""An account is created without a password unless the deployment allows a first one, and a first one is
replaced by its holder before the account does anything else. [I-23]
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.config.auth_settings import AuthSettingsInvalid, auth_settings_from
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import PASSWORD, account

_ACCOUNTS = "/admin/api/access/accounts"
_FIRST = "four tin whistles in a drawer"
_OWN = "nine amber lanterns over the weir"


def _administrator(served: ServedAccounts) -> Any:
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _created_with_a_first_password(served: ServedAccounts) -> Any:
    """Ada's browser, logged in with the password the administrator chose."""
    made = _administrator(served).post(
        _ACCOUNTS, json={"login": "ada", "password": _FIRST}, headers=served.page_headers,
    )
    assert made.status_code == 201, made.text
    browser = served.client()
    assert served.log_in(browser, "ada", _FIRST).status_code == 200
    return browser


class TestByDefault:
    def test_an_account_is_not_created_with_a_password(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        olga = _administrator(served)

        refused = olga.post(_ACCOUNTS, json={"login": "ada", "password": _FIRST}, headers=served.page_headers)

        assert refused.status_code == 422
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "password"
        assert [entry["login"] for entry in olga.get(_ACCOUNTS).json()["items"]] == ["olga"]

    def test_an_account_created_without_one_cannot_log_in_until_its_holder_sets_one(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        olga = _administrator(served)

        made = olga.post(_ACCOUNTS, json={"login": "ada"}, headers=served.page_headers)

        assert made.status_code == 201
        assert served.log_in(served.client(), "ada", _FIRST).status_code == 401
        link = olga.post(f"{_ACCOUNTS}/{made.json()['id']}/password-links", json={}, headers=served.page_headers)
        assert link.json()["kind"] == "invite"

    def test_the_setting_is_one_of_two_words(self) -> None:
        stated = {"mode": "required", "transport": "http", "public_origin": "http://localhost:8000"}

        assert not auth_settings_from(stated).initial_password_allowed
        assert auth_settings_from({**stated, "initial_password": "allowed"}).initial_password_allowed
        with pytest.raises(AuthSettingsInvalid, match="initial_password"):
            auth_settings_from({**stated, "initial_password": True})


class TestWhereAFirstPasswordIsAllowed:
    @pytest.fixture
    def served(self, tmp_path: Path) -> ServedAccounts:
        return serving_accounts(tmp_path, initial_password="allowed")

    def test_its_holder_can_do_nothing_but_replace_it_or_log_out(self, served: ServedAccounts) -> None:
        ada = _created_with_a_first_password(served)

        state = ada.get("/api/access/me")
        tokens = ada.get("/api/access/tokens")
        minted = ada.post(
            "/api/access/tokens", json={"name": "ci", "scope": {"engagements": ["ENG-A"]}},
            headers=served.page_headers,
        )
        entities = ada.get("/api/entities")

        assert state.status_code == 200 and state.json()["authenticated"] is True
        assert state.json()["principal"]["password_change_required"] is True
        for refused in (tokens, minted, entities):
            assert refused.status_code == 403, refused.text
            assert refused.json()["detail"]["details"]["reason_code"] == "password_change_required"

    def test_replacing_it_lifts_the_restriction_at_the_next_login(self, served: ServedAccounts) -> None:
        ada = _created_with_a_first_password(served)

        replaced = ada.put(
            "/api/access/password", json={"current": _FIRST, "new": _OWN}, headers=served.page_headers,
        )

        assert replaced.status_code == 204
        again = served.client()
        assert served.log_in(again, "ada", _FIRST).status_code == 401
        assert served.log_in(again, "ada", _OWN).status_code == 200
        assert again.get("/api/access/tokens").status_code == 200

    def test_logging_out_is_open_to_it(self, served: ServedAccounts) -> None:
        ada = _created_with_a_first_password(served)

        assert ada.delete("/api/access/session", headers=served.page_headers).status_code == 204
        assert ada.get("/api/access/me").json()["authenticated"] is False

    def test_a_link_lifts_it_as_well(self, served: ServedAccounts) -> None:
        _created_with_a_first_password(served)
        olga = served.client()
        assert served.log_in(olga, "olga").status_code == 200
        ada_id = next(e["id"] for e in olga.get(_ACCOUNTS).json()["items"] if e["login"] == "ada")
        link = olga.post(f"{_ACCOUNTS}/{ada_id}/password-links", json={}, headers=served.page_headers).json()

        redeemed = served.client().put(
            "/api/access/password-link", json={"link": link["link"].partition("#")[2], "password": _OWN},
            headers=served.page_headers,
        )

        assert redeemed.status_code == 204
        again = served.client()
        assert served.log_in(again, "ada", _OWN).status_code == 200
        assert again.get("/api/access/tokens").status_code == 200

    def test_an_account_whose_holder_chose_the_password_is_not_restricted(self, served: ServedAccounts) -> None:
        account(served.identity, "bo")
        bo = served.client()
        assert served.log_in(bo, "bo", PASSWORD).status_code == 200

        assert bo.get("/api/access/tokens").status_code == 200
        assert bo.get("/api/access/me").json()["principal"]["password_change_required"] is False
