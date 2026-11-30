"""Personal access tokens: made, listed and revoked by their owner, and resolved on every request.

A token is shown once, when it is made. The store keeps a keyed hash of it, its name, its scope and its
expiry. Expiry is mandatory and bounded. Every use records when and from which address; the first address a
token is used from is expected, and a later, different one is flagged until its owner has seen it.

A token is its owner's, never more: it stops working when the account does, and what it may do is decided
on each request from the owner's access at that moment, under the token's own scope.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import TokenRecord, TokenSource
from src.domain.identity.principal import Principal, PrincipalId, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.domain.identity.token_text import is_token_text, mint_token_text

_DAY = 86400
#: A token's last use is rewritten at most this often from one address.
_USE_INTERVAL_SECONDS = 60


@dataclass(frozen=True, slots=True)
class MintedToken:
    record: TokenRecord
    #: The token itself. Returned once, here, and stored nowhere.
    text: str


@dataclass(frozen=True, slots=True)
class TokenListing:
    record: TokenRecord
    sources: tuple[TokenSource, ...]

    @property
    def used_from_a_new_address(self) -> bool:
        return any(source.flagged for source in self.sources)


def mint_token(
    identity: Identity,
    principal_id: PrincipalId,
    *,
    name: str,
    scope: TokenScope,
    lifetime_days: int | None = None,
    now: int,
) -> MintedToken:
    """A new token for the account. Without a stated lifetime it lives the default period."""
    days = identity.periods.token_default_days if lifetime_days is None else lifetime_days
    if not 1 <= days <= identity.periods.token_max_days:
        raise IdentityRefused(
            "token_lifetime", f"A token lives between 1 and {identity.periods.token_max_days} days.",
        )
    if not name.strip():
        raise IdentityRefused("token_name", "A token has a name, so its owner can tell it from the others.")
    text = mint_token_text()
    token = TokenRecord(
        id=f"tok_{secrets.token_hex(8)}", principal_id=principal_id, name=name.strip(), scope=scope,
        created_at=now, expires_at=now + days * _DAY,
    )
    with identity.store.writing() as change:
        account = change.account(principal_id)
        if account is None or not account.usable_at(now):
            raise IdentityRefused("unknown_account", "There is no such account.")
        change.insert_token(token, identity.keyed_digest(change.meta().epoch, text))
    return MintedToken(token, text)


def reaches_only_detached(view: IdentityView, token: TokenRecord) -> bool:
    """A token scoped to detached engagements alone is deactivated until one of them is attached again."""
    engagements = token.scope.engagements
    return bool(engagements) and engagements <= view.detached_engagements()


def principal_of_token(identity: Identity, text: str, *, source: str | None, now: int) -> Principal | None:
    """Who the presented token belongs to now, or None: not a token, unknown, expired, revoked, or its
    account no longer usable. A use is recorded with its address."""
    if not is_token_text(text):
        return None
    with identity.store.reading() as view:
        token = view.token_by_hash(identity.keyed_digest(view.meta().epoch, text))
        if token is None or not token.usable_at(now) or reaches_only_detached(view, token):
            return None
        account = view.account(token.principal_id)
        if account is None or not account.usable_at(now):
            return None
    recently = token.last_used_at is not None and now - token.last_used_at < _USE_INTERVAL_SECONDS
    if not (recently and token.last_source == source):
        with identity.store.writing() as change:
            change.record_token_use(token.id, source, now)
    return Principal(token.principal_id, TokenCredential(token.id, token.name, token.scope))


def tokens_of(identity: Identity, principal_id: PrincipalId) -> tuple[TokenListing, ...]:
    with identity.store.reading() as view:
        return tuple(TokenListing(token, view.token_sources(token.id)) for token in view.tokens_of(principal_id))


def all_tokens(identity: Identity) -> tuple[TokenListing, ...]:
    """Every token of every account, for a system administrator."""
    with identity.store.reading() as view:
        return tuple(TokenListing(token, view.token_sources(token.id)) for token in view.tokens())


def revoke_token(identity: Identity, token_id: str, *, on_behalf_of: PrincipalId | None, now: int) -> None:
    """Revoke the token. `on_behalf_of` is its owner revoking their own; None is a system administrator revoking any."""
    with identity.store.writing() as change:
        token = change.token(token_id)
        if token is None:
            raise IdentityRefused("unknown_token", "There is no such token.")
        if on_behalf_of is not None and token.principal_id != on_behalf_of:
            # The same answer as for a token that does not exist: whose it is is not this caller's to learn.
            raise IdentityRefused("unknown_token", "There is no such token.")
        if change.revoke_token(token_id, now):
            record(identity, change, now, "token-revoked", {"token": token_id})


def acknowledge_new_addresses(identity: Identity, token_id: str, *, owner: PrincipalId) -> None:
    with identity.store.writing() as change:
        token = change.token(token_id)
        if token is None or token.principal_id != owner:
            raise IdentityRefused("unknown_token", "There is no such token.")
        change.acknowledge_token_sources(token_id)
