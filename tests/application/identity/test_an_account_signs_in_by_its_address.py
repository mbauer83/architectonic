"""A local account signs in with its e-mail address or its login name; text that names more than one
account signs in none of them. [AC.9, Q 24]

The first system administrator is made on the host with a login name and no address, and keeps signing in
with it. An account of the identity provider is no reading of the text: it has no password here.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.application.identity.accounts import create_account
from src.application.identity.context import Identity
from src.application.identity.recovery import create_first_owner
from src.application.identity.sessions import LoginRefused, log_in
from tests.support.identity_fixtures import (
    NOW,
    PASSWORD,
    CountingHasher,
    account,
    account_sharing_an_address,
    identity_in,
)


@pytest.fixture
def identity(tmp_path: Path) -> Identity:
    return identity_in(tmp_path)


def _signs_in(identity: Identity, typed: str) -> str | None:
    logged_in = log_in(identity, login=typed, password=PASSWORD, now=NOW)
    return None if isinstance(logged_in, LoginRefused) else str(logged_in.principal.id)


def _local(identity: Identity, login: str, email: str) -> str:
    made = create_account(identity, login=login, password=PASSWORD, email=email, actor="test", now=NOW)
    return str(made.id)


def test_an_account_signs_in_with_its_address_in_any_case(identity: Identity) -> None:
    ada = account(identity, "ada")

    assert _signs_in(identity, "ada@example.org") == ada.id
    assert _signs_in(identity, "  Ada@Example.ORG ") == ada.id
    assert _signs_in(identity, "ada") == ada.id, "and with its login name"


def test_the_first_administrator_signs_in_with_the_name_it_was_made_with(identity: Identity) -> None:
    admin = create_first_owner(identity, login="admin", password=PASSWORD, by="operator", now=NOW)

    assert admin.email is None
    assert _signs_in(identity, "admin") == admin.id


def test_an_address_several_accounts_share_signs_in_none_of_them(identity: Identity) -> None:
    """No account is given an address another has any more; a store that holds such a pair anyway signs
    neither in by it."""
    ada = _local(identity, "ada", "team@example.org")
    bo = str(account_sharing_an_address(identity, "bo", "team@example.org").id)

    assert _signs_in(identity, "team@example.org") is None
    assert (_signs_in(identity, "ada"), _signs_in(identity, "bo")) == (ada, bo), "each still signs in by name"


def test_a_login_name_that_is_another_accounts_address_signs_in_neither(identity: Identity) -> None:
    named = _local(identity, "cy@example.org", "cy.private@example.net")
    _local(identity, "dee", "cy@example.org")

    assert _signs_in(identity, "cy@example.org") is None
    assert _signs_in(identity, "cy.private@example.net") == named


def test_an_account_whose_login_is_its_own_address_is_one_account(identity: Identity) -> None:
    eve = _local(identity, "eve@example.org", "eve@example.org")

    assert _signs_in(identity, "eve@example.org") == eve


def test_an_account_of_the_identity_provider_does_not_make_an_address_ambiguous(identity: Identity) -> None:
    ada = _local(identity, "ada", "ada@example.org")
    provided = str(account_sharing_an_address(identity, "ada-sso", "ada@example.org").id)
    with identity.store.writing() as change:
        change.link_external("https://idp.example", "sub-ada", provided, NOW)  # type: ignore[arg-type]

    assert _signs_in(identity, "ada@example.org") == ada
    assert _signs_in(identity, "ada-sso") is None, "the provider's account signs in there and nowhere else"


def test_where_passwords_are_for_break_glass_only_the_address_of_one_of_them_signs_in(tmp_path: Path) -> None:
    identity = replace(identity_in(tmp_path), password_logins=frozenset({"olga"}))
    olga = _local(identity, "olga", "olga@example.org")
    _local(identity, "sam", "sam@example.org")

    assert _signs_in(identity, "olga@example.org") == olga
    assert _signs_in(identity, "sam@example.org") is None
    assert _signs_in(identity, "sam") is None


def test_an_unknown_and_an_ambiguous_address_fail_alike_and_cost_alike(identity: Identity) -> None:
    _local(identity, "ada", "team@example.org")
    account_sharing_an_address(identity, "bo", "team@example.org")
    hasher = identity.hasher
    assert isinstance(hasher, CountingHasher)
    spent = hasher.verifications

    assert isinstance(log_in(identity, login="nobody@example.org", password=PASSWORD, now=NOW), LoginRefused)
    after_unknown = hasher.verifications
    assert isinstance(log_in(identity, login="team@example.org", password=PASSWORD, now=NOW), LoginRefused)

    assert after_unknown - spent == hasher.verifications - after_unknown == 1
