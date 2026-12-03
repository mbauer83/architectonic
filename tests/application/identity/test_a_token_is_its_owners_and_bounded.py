"""Personal access tokens at the use-case level (acceptance 1.4, 1.4b; C2, C20, SC21)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.application.identity.accounts import disable_account
from src.application.identity.context import IdentityRefused
from src.application.identity.sessions import log_in, principal_of_session
from src.application.identity.tokens import (
    acknowledge_new_addresses,
    all_tokens,
    mint_token,
    principal_of_token,
    revoke_token,
    tokens_of,
)
from src.domain.identity.token_scope import TokenScope
from tests.support.identity_fixtures import NOW, PASSWORD, account, identity_in

_SCOPE = TokenScope(engagements=frozenset({"ENG-A"}))
_DAY = 86400


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
def test_a_token_resolves_to_its_owner_with_its_scope(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    minted = mint_token(identity, ada.id, name="laptop agent", scope=_SCOPE, now=NOW)
    principal = principal_of_token(identity, minted.text, source="10.20.1.5", now=NOW + 1)

    assert principal is not None and principal.id == ada.id
    assert principal.token is not None
    assert (principal.token.name, principal.token.scope) == ("laptop agent", _SCOPE)
    assert not principal.in_session


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
def test_without_a_stated_lifetime_a_token_lives_thirty_days(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)

    assert minted.record.expires_at == NOW + 30 * _DAY
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 30 * _DAY - 1) is not None
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 30 * _DAY) is None


@pytest.mark.parametrize("days", [91, 365, 0, -1])
def test_a_lifetime_outside_one_to_ninety_days_is_refused(tmp_path: Path, days: int) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    with pytest.raises(IdentityRefused) as refusal:
        mint_token(identity, ada.id, name="agent", scope=_SCOPE, lifetime_days=days, now=NOW)

    assert refusal.value.code == "token_lifetime"
    assert tokens_of(identity, ada.id) == ()


def test_ninety_days_is_accepted(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    assert mint_token(identity, ada.id, name="agent", scope=_SCOPE, lifetime_days=90, now=NOW).record.expires_at == (
        NOW + 90 * _DAY
    )


def test_the_stored_row_is_not_the_token(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)

    path = tmp_path / "identity" / "identity.sqlite3"
    values = [str(value) for row in sqlite3.connect(path).execute("SELECT * FROM tokens") for value in row]

    assert minted.text.encode() not in path.read_bytes()
    assert all(minted.text not in value for value in values)
    assert all(principal_of_token(identity, value, source=None, now=NOW + 1) is None for value in values)


def test_a_token_hashed_under_another_pepper_is_not_accepted(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, pepper=b"the deployment's pepper")
    ada = account(identity, "ada")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
    identity.store.close()  # type: ignore[attr-defined]

    assert principal_of_token(identity_in(tmp_path, pepper=b"another"), minted.text, source=None, now=NOW) is None


def test_a_use_from_a_second_address_is_flagged_until_the_owner_has_seen_it(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)

    principal_of_token(identity, minted.text, source="10.20.1.5", now=NOW + 10)
    (listing,) = tokens_of(identity, ada.id)
    assert not listing.used_from_a_new_address
    assert (listing.record.last_used_at, listing.record.last_source) == (NOW + 10, "10.20.1.5")

    principal_of_token(identity, minted.text, source="203.0.113.9", now=NOW + 20)
    (listing,) = tokens_of(identity, ada.id)
    assert listing.used_from_a_new_address
    assert [source.source for source in listing.sources if source.flagged] == ["203.0.113.9"]
    assert listing.record.last_source == "203.0.113.9"

    acknowledge_new_addresses(identity, minted.record.id, owner=ada.id)
    (listing,) = tokens_of(identity, ada.id)
    assert not listing.used_from_a_new_address


def test_a_revoked_token_is_refused_at_the_next_request(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 1) is not None

    revoke_token(identity, minted.record.id, on_behalf_of=ada.id, now=NOW + 2)

    assert principal_of_token(identity, minted.text, source=None, now=NOW + 3) is None


def test_nobody_revokes_anothers_token_as_their_own_and_an_owner_revokes_any(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada, grace = account(identity, "ada"), account(identity, "grace")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)

    with pytest.raises(IdentityRefused) as refusal:
        revoke_token(identity, minted.record.id, on_behalf_of=grace.id, now=NOW + 1)
    assert refusal.value.code == "unknown_token"
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 2) is not None

    assert [listing.record.id for listing in all_tokens(identity)] == [minted.record.id]
    revoke_token(identity, minted.record.id, on_behalf_of=None, now=NOW + 3)
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 4) is None


def test_disabling_an_account_ends_its_token_and_its_session_in_one_action(tmp_path: Path) -> None:
    """Acceptance 1.4b: within one request of the disable, both are refused."""
    identity = identity_in(tmp_path)
    account(identity, "owner", administrator=True)
    ada = account(identity, "ada")
    minted = mint_token(identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 1) is not None
    assert principal_of_session(identity, session_id, now=NOW + 1) is not None

    disable_account(identity, ada.id, now=NOW + 2)

    assert principal_of_token(identity, minted.text, source=None, now=NOW + 2) is None
    assert principal_of_session(identity, session_id, now=NOW + 2) is None
    (listing,) = tokens_of(identity, ada.id)
    assert listing.record.revoked_at == NOW + 2, "revoked, so re-enabling the account does not bring it back"


def test_a_token_of_an_expired_account_is_refused(tmp_path: Path) -> None:
    from src.application.identity.accounts import create_account

    identity = identity_in(tmp_path)
    auditor = create_account(
        identity, login="auditor", password=PASSWORD, expires_at=NOW + 100, actor="test", now=NOW,
    )
    minted = mint_token(identity, auditor.id, name="agent", scope=_SCOPE, now=NOW)

    assert principal_of_token(identity, minted.text, source=None, now=NOW + 99) is not None
    assert principal_of_token(identity, minted.text, source=None, now=NOW + 100) is None


def test_something_that_is_not_a_token_is_not_looked_up(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)

    assert principal_of_token(identity, "Mcp-Session-Id-1234", source=None, now=NOW) is None
    assert principal_of_token(identity, "", source=None, now=NOW) is None
