"""An e-mail address names one account: it is what that account signs in with and where its password
links are sent. An address another account has is refused when an account is made or changed, and when
the identity provider makes one; a provider that later says a linked account's address is another's
does not move it there. [owner 2026-11-30 (1), AC.9]"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.identity.accounts import create_account
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.profile import change_profile
from src.application.identity.single_sign_on import GroupMapping, ProviderIdentity, sign_in
from tests.support.identity_fixtures import NOW, PASSWORD, account, identity_in

_ISSUER = "https://login.example.org/realms/main"


@pytest.fixture
def identity(tmp_path: Path) -> Identity:
    return identity_in(tmp_path)


def _email_of(identity: Identity, account_id: str) -> str | None:
    with identity.store.reading() as view:
        found = view.account(account_id)  # type: ignore[arg-type]
    assert found is not None
    return found.email


def test_an_account_is_not_made_with_another_accounts_address_in_any_case(identity: Identity) -> None:
    account(identity, "ada")

    with pytest.raises(IdentityRefused) as refused:
        create_account(identity, login="bo", password=PASSWORD, email="ADA@example.org", actor="t", now=NOW)

    assert refused.value.code == "email_taken"
    with identity.store.reading() as view:
        assert view.account_by_login("bo") is None


def test_an_account_is_not_given_another_accounts_address_but_keeps_its_own(identity: Identity) -> None:
    account(identity, "ada")
    bo = account(identity, "bo")

    with pytest.raises(IdentityRefused):
        change_profile(identity, bo.id, email="ada@example.org")
    change_profile(identity, bo.id, email="bo@example.org")

    assert _email_of(identity, bo.id) == "bo@example.org"


def test_the_provider_makes_no_account_with_another_accounts_address(identity: Identity) -> None:
    account(identity, "ada")
    arriving = ProviderIdentity(_ISSUER, "sub-x", username="x", email="ada@example.org")

    with pytest.raises(IdentityRefused) as refused:
        sign_in(identity, arriving, GroupMapping({}), now=NOW)

    assert refused.value.code == "email_taken"
    with identity.store.reading() as view:
        assert view.account_of_external(_ISSUER, "sub-x") is None


def test_the_provider_does_not_move_a_linked_accounts_address_onto_another_accounts(identity: Identity) -> None:
    account(identity, "ada")
    first = sign_in(identity, ProviderIdentity(_ISSUER, "sub-s", username="sam", email="sam@example.org"),
                    GroupMapping({}), now=NOW)

    again = sign_in(identity, ProviderIdentity(_ISSUER, "sub-s", username="sam", email="ada@example.org"),
                    GroupMapping({}), now=NOW + 60)

    assert again.principal.id == first.principal.id
    assert _email_of(identity, first.principal.id) == "sam@example.org"
