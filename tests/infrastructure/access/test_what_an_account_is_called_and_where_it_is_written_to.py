"""An account's display name and its e-mail address are changed — the name by its holder, both by a system
administrator, neither for an account of the identity provider. [G3]

The address is where a link that sets the account's password is sent, so changing it is a way to take the
account: it is not its holder's own to change through a session that may have been left open.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ME = "/api/access/me"
_ISSUER = "https://idp.example"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _as(served: ServedAccounts, login: str, **made: Any) -> tuple[Any, str]:
    made_account = account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made_account.id


def _stored(served: ServedAccounts, account_id: str) -> tuple[str | None, str | None]:
    with served.identity.store.reading() as view:
        found = view.account(account_id)  # type: ignore[arg-type]
    assert found is not None
    return found.display_name, found.email


class TestOnesOwnName:
    def test_is_changed_and_the_answer_is_the_callers_state(self, served: ServedAccounts) -> None:
        ada, ada_id = _as(served, "ada")

        changed = ada.patch(_ME, json={"display_name": "  Ada   Lovelace "}, headers=served.page_headers)

        assert changed.status_code == 200, changed.text
        assert changed.json()["principal"]["display_name"] == "Ada Lovelace"
        assert _stored(served, ada_id) == ("Ada Lovelace", "ada@example.org"), "and her address is as it was"

    def test_is_removed_by_null_and_refused_when_it_is_nothing_or_too_long(self, served: ServedAccounts) -> None:
        ada, ada_id = _as(served, "ada")
        page = served.page_headers

        assert ada.patch(_ME, json={"display_name": "   "}, headers=page).status_code == 422
        assert ada.patch(_ME, json={"display_name": "x" * 129}, headers=page).status_code == 422
        assert _stored(served, ada_id)[0] == "Ada"
        assert ada.patch(_ME, json={"display_name": None}, headers=page).status_code == 200
        assert _stored(served, ada_id)[0] is None

    def test_her_address_is_not_hers_to_change_here(self, served: ServedAccounts) -> None:
        ada, ada_id = _as(served, "ada")

        refused = ada.patch(
            _ME, json={"display_name": "Ada", "email": "mallory@elsewhere.example"}, headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert _stored(served, ada_id)[1] == "ada@example.org"

    def test_is_not_changed_by_a_token(self, served: ServedAccounts) -> None:
        from src.application.identity.tokens import mint_token  # noqa: PLC0415
        from src.domain.identity.token_scope import TokenScope  # noqa: PLC0415
        from tests.support.access_fixtures import ENGAGEMENT  # noqa: PLC0415

        _ada, ada_id = _as(served, "ada")
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, ada_id, name="agent", scope=scope, now=NOW).text  # type: ignore[arg-type]

        refused = served.client().patch(
            _ME, json={"display_name": "Agent"}, headers={"Authorization": f"Bearer {token}"},
        )

        assert refused.status_code == 403, refused.text
        assert _stored(served, ada_id)[0] == "Ada"


class TestByAnAdministrator:
    def test_both_are_changed_and_a_field_left_out_is_left(self, served: ServedAccounts) -> None:
        olga, _ = _as(served, "olga", administrator=True, role=None)
        ada = account(served.identity, "ada")
        address, page = f"/admin/api/access/accounts/{ada.id}", served.page_headers

        renamed = olga.patch(address, json={"display_name": "Ada L."}, headers=page)
        moved = olga.patch(address, json={"email": "ada@new.example"}, headers=page)

        assert renamed.status_code == moved.status_code == 200, (renamed.text, moved.text)
        assert (moved.json()["display_name"], moved.json()["email"]) == ("Ada L.", "ada@new.example")

    @pytest.mark.parametrize("address", ["not an address", "a@b", "two@@example.org", "a b@example.org", ""])
    def test_what_is_not_an_address_is_refused(self, served: ServedAccounts, address: str) -> None:
        olga, _ = _as(served, "olga", administrator=True, role=None)
        ada = account(served.identity, "ada")

        refused = olga.patch(
            f"/admin/api/access/accounts/{ada.id}", json={"email": address}, headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "email"
        assert _stored(served, ada.id)[1] == "ada@example.org"


class TestAnAccountOfTheIdentityProvider:
    """It is called what the provider says, at every login: a change here would be shown and then undone."""

    def test_is_renamed_by_nobody_here(self, served: ServedAccounts) -> None:
        olga, _ = _as(served, "olga", administrator=True, role=None)
        sam, sam_id = _as(served, "sam")
        with served.identity.store.writing() as change:
            change.link_external(_ISSUER, "subject-of-sam", sam_id, NOW)  # type: ignore[arg-type]
        page = served.page_headers

        by_himself = sam.patch(_ME, json={"display_name": "Samuel"}, headers=page)
        by_her = olga.patch(f"/admin/api/access/accounts/{sam_id}", json={"email": "s@x.example"}, headers=page)

        assert by_himself.status_code == by_her.status_code == 409, (by_himself.text, by_her.text)
        assert _stored(served, sam_id) == ("Sam", "sam@example.org")


def test_an_address_another_account_has_is_refused_on_its_field(served: ServedAccounts) -> None:
    olga, _ = _as(served, "olga", administrator=True, role=None)
    account(served.identity, "ada")
    _bo, bo_id = _as(served, "bo")

    refused = olga.patch(
        f"/admin/api/access/accounts/{bo_id}", json={"email": "ada@example.org"}, headers=served.page_headers,
    )

    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "email"
    assert _stored(served, bo_id)[1] == "bo@example.org"
