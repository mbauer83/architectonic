"""What the MCP authorization server issues: codes, access tokens and refresh tokens for an account.

An OAuth client acts for a person, within what that person may do and within the scopes they approved —
the same position a personal access token is in. So a token issued here becomes the same kind of
principal: the account, with a token credential whose scope is the approved scopes read as a ceiling. One
ceiling function and one decision function then cover both, and administration is as unreachable for an
OAuth client as for a personal access token.

Three things are particular to these grants:

* **One resource.** A grant is for the one MCP address the client named (RFC 8707) and is accepted
  nowhere else, so a token obtained for one mount cannot be replayed at another.
* **A code is redeemed once**, with the PKCE verifier and the redirect address it was issued for.
* **Refresh tokens rotate.** Each use ends the token used and issues a new pair. A refresh token presented
  a second time means two parties hold it, so everything issued from it ends.

Secrets are stored as keyed hashes under the store's epoch, like sessions and personal access tokens: a
restored store accepts none of them.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass

from src.application.identity.context import Identity
from src.application.identity.ports import IdentityChange
from src.application.identity.records import OAuthGrant
from src.domain.identity.principal import Principal, PrincipalId, TokenCredential
from src.domain.identity.token_scope import TokenScope

SCOPE_READ = "arch:read"
SCOPE_WRITE = "arch:write"
SCOPE_ASSURANCE = "arch:assurance"
#: Every scope there is. None of them is administration: no scope reaches it.
SCOPES = (SCOPE_READ, SCOPE_WRITE, SCOPE_ASSURANCE)

ACCESS_PREFIX = "arch_oat_"
REFRESH_PREFIX = "arch_ort_"
CODE_SECONDS = 300


@dataclass(frozen=True, slots=True)
class OAuthLifetimes:
    access_seconds: int = 3600
    refresh_seconds: int = 30 * 86400


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    scopes: tuple[str, ...]


class GrantRefused(Exception):
    """The code or refresh token is not one that can be used: unknown, used, expired, or another client's."""


def granted_scopes(requested: tuple[str, ...] | list[str] | None) -> tuple[str, ...]:
    """The scopes a request may be given: the known ones it names, reading always among them."""
    wanted = set(requested or ()) & set(SCOPES)
    return tuple(scope for scope in SCOPES if scope in wanted or scope == SCOPE_READ)


def _digest(identity: Identity, change: IdentityChange, secret: str) -> str:
    return identity.keyed_digest(change.meta().epoch, secret)


def issue_code(
    identity: Identity,
    *,
    client_id: str,
    client_name: str,
    principal_id: PrincipalId,
    scopes: tuple[str, ...],
    resource: str,
    code_challenge: str,
    redirect_uri: str,
    redirect_uri_provided_explicitly: bool,
    now: int,
) -> str:
    """An authorization code for the account's approval of the client's request.

    The code's row is the approval's record: it keeps the name the client was shown under and when it was
    approved, which the tokens issued from it do not repeat."""
    code = secrets.token_urlsafe(32)
    grant = OAuthGrant(
        kind="code", family=secrets.token_hex(16), client_id=client_id, principal_id=principal_id,
        scopes=granted_scopes(scopes), resource=resource, expires_at=now + CODE_SECONDS,
        detail={
            "code_challenge": code_challenge, "redirect_uri": redirect_uri,
            "redirect_uri_provided_explicitly": redirect_uri_provided_explicitly,
            "client_name": client_name, "approved_at": now,
        },
    )
    with identity.store.writing() as change:
        change.insert_oauth_grant(grant, _digest(identity, change, code))
    return code


def code_grant(identity: Identity, code: str, *, client_id: str, now: int) -> OAuthGrant | None:
    """The grant a code stands for, if it is this client's and can still be redeemed."""
    with identity.store.reading() as view:
        grant = view.oauth_grant(identity.keyed_digest(view.meta().epoch, code))
    if grant is None or grant.kind != "code" or grant.client_id != client_id or not grant.usable_at(now):
        return None
    return grant


def verifies_pkce(grant: OAuthGrant, code_verifier: str) -> bool:
    """Whether `code_verifier` is the one whose S256 challenge the code was issued for."""
    challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).rstrip(b"=").decode()
    return hmac.compare_digest(challenge, str(grant.detail.get("code_challenge", "")))


def _issue_pair(
    identity: Identity, change: IdentityChange, source: OAuthGrant, lifetimes: OAuthLifetimes, now: int,
) -> IssuedTokens:
    access = ACCESS_PREFIX + secrets.token_urlsafe(32)
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    for kind, secret, lifetime in (
        ("access", access, lifetimes.access_seconds), ("refresh", refresh, lifetimes.refresh_seconds),
    ):
        change.insert_oauth_grant(
            OAuthGrant(
                kind=kind, family=source.family, client_id=source.client_id,  # type: ignore[arg-type]
                principal_id=source.principal_id, scopes=source.scopes, resource=source.resource,
                expires_at=now + lifetime,
            ),
            _digest(identity, change, secret),
        )
    return IssuedTokens(access, refresh, lifetimes.access_seconds, source.scopes)


def redeem_code(
    identity: Identity, code: str, *, client_id: str, lifetimes: OAuthLifetimes, now: int,
) -> IssuedTokens:
    """Tokens for a code, once. A code presented again ends what the first use issued."""
    with identity.store.writing() as change:
        digest = _digest(identity, change, code)
        grant = change.oauth_grant(digest)
        if grant is None or grant.kind != "code" or grant.client_id != client_id:
            raise GrantRefused("unknown code")
        replayed = GrantRefused("the code was already used")
        if grant.ended_at is not None:
            # Ended inside the change; the refusal is raised after it commits, or it would undo the ending.
            change.end_oauth_family(grant.family, now)
        elif now >= grant.expires_at:
            raise GrantRefused("the code has expired")
        else:
            account = change.account(grant.principal_id)
            if account is None or not account.usable_at(now):
                raise GrantRefused("the account cannot be used")
            change.end_oauth_grant(digest, now)
            return _issue_pair(identity, change, grant, lifetimes, now)
    raise replayed


def refresh_grant(identity: Identity, refresh_token: str, *, client_id: str, now: int) -> OAuthGrant | None:
    with identity.store.reading() as view:
        grant = view.oauth_grant(identity.keyed_digest(view.meta().epoch, refresh_token))
    if grant is None or grant.kind != "refresh" or grant.client_id != client_id:
        return None
    return grant


def rotate(
    identity: Identity, refresh_token: str, *, client_id: str, scopes: tuple[str, ...] | None,
    lifetimes: OAuthLifetimes, now: int,
) -> IssuedTokens:
    """A new access and refresh token for a refresh token, which ends with this use."""
    with identity.store.writing() as change:
        digest = _digest(identity, change, refresh_token)
        grant = change.oauth_grant(digest)
        if grant is None or grant.kind != "refresh" or grant.client_id != client_id:
            raise GrantRefused("unknown refresh token")
        replayed = GrantRefused("the refresh token was already used")
        if grant.ended_at is None:
            account = change.account(grant.principal_id)
            if now >= grant.expires_at or account is None or not account.usable_at(now):
                raise GrantRefused("the refresh token cannot be used")
            if scopes is not None and not set(scopes) <= set(grant.scopes):
                raise GrantRefused("a refresh cannot widen what was approved")
            narrowed = tuple(scope for scope in grant.scopes if scopes is None or scope in scopes)
            change.end_oauth_family(grant.family, now)
            return _issue_pair(identity, change, OAuthGrant(
                kind="refresh", family=grant.family, client_id=grant.client_id, principal_id=grant.principal_id,
                scopes=narrowed, resource=grant.resource, expires_at=grant.expires_at,
            ), lifetimes, now)
        # Presented twice: someone else holds it too. Everything issued from it ends — inside the change,
        # with the refusal raised after it commits.
        change.end_oauth_family(grant.family, now)
    raise replayed


def end_what_a_spent_secret_issued(identity: Identity, secret: str, *, client_id: str, now: int) -> None:
    """A code or refresh token that was already used is being presented again: end its family.

    For callers that only look a secret up before deciding — the look-up answers "not usable", and this
    is what makes a second presentation cost the first presenter its tokens too."""
    with identity.store.writing() as change:
        grant = change.oauth_grant(_digest(identity, change, secret))
        if grant is not None and grant.client_id == client_id and grant.ended_at is not None:
            change.end_oauth_family(grant.family, now)


def revoke(identity: Identity, token: str, *, client_id: str, now: int) -> None:
    """End a token and everything of its family. Unknown tokens and another client's are left alone, silently."""
    with identity.store.writing() as change:
        grant = change.oauth_grant(_digest(identity, change, token))
        if grant is not None and grant.client_id == client_id:
            change.end_oauth_family(grant.family, now)


@dataclass(frozen=True, slots=True)
class OAuthAccess:
    """Who an OAuth access token acts for, and the bounds it was issued with."""

    principal: Principal
    resource: str
    scopes: tuple[str, ...]
    client_id: str


def access_of(identity: Identity, token: str, *, engagement: str | None, now: int) -> OAuthAccess | None:
    """The account an access token acts for, as a token principal whose scope is the approved scopes.

    None for anything that is not a usable access token of a usable account."""
    if not token.startswith(ACCESS_PREFIX):
        return None
    with identity.store.reading() as view:
        grant = view.oauth_grant(identity.keyed_digest(view.meta().epoch, token))
        if grant is None or grant.kind != "access" or not grant.usable_at(now):
            return None
        account = view.account(grant.principal_id)
    if account is None or not account.usable_at(now) or engagement is None:
        return None
    scope = TokenScope(
        engagements=frozenset({engagement}), write=SCOPE_WRITE in grant.scopes,
        assurance=SCOPE_ASSURANCE in grant.scopes,
    )
    credential = TokenCredential(token_id=f"oauth:{grant.family}", name=f"OAuth client {grant.client_id}", scope=scope)
    return OAuthAccess(Principal(grant.principal_id, credential), grant.resource, grant.scopes, grant.client_id)
