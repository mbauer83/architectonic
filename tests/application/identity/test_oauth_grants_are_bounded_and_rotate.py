"""What the MCP authorization server issues is bounded like a personal access token, and rotates. [8.2; C1, C2]"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import pytest

from src.application.identity.accounts import disable_account
from src.application.identity.oauth_grants import (
    SCOPE_ASSURANCE,
    SCOPE_READ,
    SCOPE_WRITE,
    GrantRefused,
    OAuthLifetimes,
    access_of,
    code_grant,
    granted_scopes,
    issue_code,
    redeem_code,
    revoke,
    rotate,
    verifies_pkce,
)
from src.application.identity.restoration import restore
from src.domain.identity.principal import TokenCredential
from tests.support.identity_fixtures import ENGAGEMENT, NOW, account, identity_in

_CLIENT = "https://client.example/metadata.json"
_RESOURCE = "https://arch.example.org/mcp/read"
_VERIFIER = "v" * 64
_CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(_VERIFIER.encode()).digest()).rstrip(b"=").decode()
_LIFETIMES = OAuthLifetimes()


def _code(identity, ada, scopes=(SCOPE_READ,), *, client=_CLIENT, now=NOW) -> str:  # type: ignore[no-untyped-def]
    return issue_code(
        identity, client_id=client, client_name="Client", principal_id=ada.id, scopes=tuple(scopes), resource=_RESOURCE,
        code_challenge=_CHALLENGE, redirect_uri="http://127.0.0.1:7777/callback",
        redirect_uri_provided_explicitly=True, now=now,
    )


def _tokens(identity, ada, scopes=(SCOPE_READ,)):  # type: ignore[no-untyped-def]
    return redeem_code(identity, _code(identity, ada, scopes), client_id=_CLIENT, lifetimes=_LIFETIMES, now=NOW)


def _again(identity, refresh_token: str, now: int):  # type: ignore[no-untyped-def]
    return rotate(identity, refresh_token, client_id=_CLIENT, scopes=None, lifetimes=_LIFETIMES, now=now)


class TestScopes:
    def test_reading_is_always_among_them_and_unknown_ones_are_dropped(self) -> None:
        assert granted_scopes(None) == (SCOPE_READ,)
        assert granted_scopes(["arch:write", "arch:administer", "offline_access"]) == (SCOPE_READ, SCOPE_WRITE)

    def test_no_scope_reaches_administration(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        owner = account(identity, "owner", administrator=True)
        issued = _tokens(identity, owner, (SCOPE_READ, SCOPE_WRITE, SCOPE_ASSURANCE))

        access = access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW)

        assert access is not None
        credential = access.principal.credential
        assert isinstance(credential, TokenCredential), "the same kind of principal a personal access token is"
        assert (credential.scope.write, credential.scope.assurance, credential.scope.destructive) == (True, True, False)
        assert not credential.scope.admits_action("administer")

    def test_a_read_grant_is_a_read_only_token_of_the_account(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        ada = account(identity, "ada")

        access = access_of(identity, _tokens(identity, ada).access_token, engagement=ENGAGEMENT, now=NOW)

        assert access is not None
        assert access.principal.id == ada.id
        assert access.principal.token is not None and access.principal.token.scope.write is False
        assert access.resource == _RESOURCE


class TestACode:
    def test_it_is_redeemed_once_and_a_second_use_ends_what_the_first_issued(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        ada = account(identity, "ada")
        code = _code(identity, ada)
        issued = redeem_code(identity, code, client_id=_CLIENT, lifetimes=_LIFETIMES, now=NOW)

        with pytest.raises(GrantRefused, match="already used"):
            redeem_code(identity, code, client_id=_CLIENT, lifetimes=_LIFETIMES, now=NOW + 1)

        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 2) is None

    def test_another_client_cannot_redeem_it(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        code = _code(identity, account(identity, "ada"))

        assert code_grant(identity, code, client_id="https://other.example/c.json", now=NOW) is None
        with pytest.raises(GrantRefused):
            redeem_code(identity, code, client_id="https://other.example/c.json", lifetimes=_LIFETIMES, now=NOW)

    def test_it_lasts_five_minutes(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        code = _code(identity, account(identity, "ada"))

        assert code_grant(identity, code, client_id=_CLIENT, now=NOW + 299) is not None
        assert code_grant(identity, code, client_id=_CLIENT, now=NOW + 300) is None

    def test_it_is_bound_to_the_pkce_verifier_it_was_issued_for(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        grant = code_grant(identity, _code(identity, account(identity, "ada")), client_id=_CLIENT, now=NOW)

        assert grant is not None
        assert verifies_pkce(grant, _VERIFIER)
        assert not verifies_pkce(grant, "w" * 64)


class TestRefresh:
    def test_each_use_ends_the_token_used_and_issues_a_new_pair(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        first = _tokens(identity, account(identity, "ada"))

        second = _again(identity, first.refresh_token, NOW + 10)

        assert second.refresh_token != first.refresh_token
        assert access_of(identity, first.access_token, engagement=ENGAGEMENT, now=NOW + 11) is None
        assert access_of(identity, second.access_token, engagement=ENGAGEMENT, now=NOW + 11) is not None

    def test_a_refresh_token_presented_twice_ends_everything_issued_from_it(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        first = _tokens(identity, account(identity, "ada"))
        second = _again(identity, first.refresh_token, NOW + 10)

        with pytest.raises(GrantRefused, match="already used"):
            rotate(identity, first.refresh_token, client_id=_CLIENT, scopes=None, lifetimes=_LIFETIMES, now=NOW + 20)

        assert access_of(identity, second.access_token, engagement=ENGAGEMENT, now=NOW + 21) is None
        with pytest.raises(GrantRefused):
            rotate(identity, second.refresh_token, client_id=_CLIENT, scopes=None, lifetimes=_LIFETIMES, now=NOW + 22)

    def test_a_refresh_narrows_and_never_widens(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        ada = account(identity, "ada")
        both = _tokens(identity, ada, (SCOPE_READ, SCOPE_WRITE))
        read_only = _tokens(identity, ada, (SCOPE_READ,))

        narrowed = rotate(
            identity, both.refresh_token, client_id=_CLIENT, scopes=(SCOPE_READ,), lifetimes=_LIFETIMES, now=NOW + 5,
        )
        with pytest.raises(GrantRefused, match="widen"):
            rotate(
                identity, read_only.refresh_token, client_id=_CLIENT, scopes=(SCOPE_READ, SCOPE_WRITE),
                lifetimes=_LIFETIMES, now=NOW + 5,
            )

        assert narrowed.scopes == (SCOPE_READ,)


class TestWhatEndsAGrant:
    def test_an_access_token_lasts_an_hour(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        issued = _tokens(identity, account(identity, "ada"))

        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 3599) is not None
        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 3600) is None

    def test_disabling_the_account_ends_them_with_everything_else(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        ada = account(identity, "ada")
        issued = _tokens(identity, ada)

        disable_account(identity, ada.id, now=NOW + 1)

        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 2) is None
        with pytest.raises(GrantRefused):
            rotate(identity, issued.refresh_token, client_id=_CLIENT, scopes=None, lifetimes=_LIFETIMES, now=NOW + 2)

    def test_the_client_revokes_its_own_and_not_anothers(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        issued = _tokens(identity, account(identity, "ada"))

        revoke(identity, issued.refresh_token, client_id="https://other.example/c.json", now=NOW + 1)
        still = access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 2)
        revoke(identity, issued.refresh_token, client_id=_CLIENT, now=NOW + 3)

        assert still is not None
        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 4) is None

    def test_a_restored_store_accepts_none_of_them(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        issued = _tokens(identity, account(identity, "ada"))

        restore(identity, by="operator", now=NOW + 1)

        assert access_of(identity, issued.access_token, engagement=ENGAGEMENT, now=NOW + 2) is None

    def test_a_refresh_token_is_not_an_access_token(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        issued = _tokens(identity, account(identity, "ada"))

        assert access_of(identity, issued.refresh_token, engagement=ENGAGEMENT, now=NOW) is None
