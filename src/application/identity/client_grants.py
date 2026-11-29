"""What an account has allowed MCP clients to do for it, as a person reads and withdraws it.

One approval of a client is one *grant*: the authorization code the user's answer produced and every
access and refresh token issued from it since, which share a family. The family is the grant's name. It
is not a credential: nobody can act with it, so it can be listed and named to end the grant.

A grant is listed while anything issued under it can still be used. Ending one ends its whole family and
is written to the revocation journal, so a store restored from a backup ends it again. There is no
"client" to remove: a client the account no longer wants is removed by ending its grants.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby

from src.application.identity.accounts import record
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.records import OAuthGrant
from src.domain.identity.principal import PrincipalId

#: The journal entry for an ended grant; the restoration replays it.
GRANT_ENDED = "client-grant-ended"


@dataclass(frozen=True, slots=True)
class ClientGrant:
    """One approval of a client by an account, while anything issued under it can still be used."""

    id: str
    client_id: str
    #: The name the client was shown under when it was approved.
    client_name: str
    principal_id: PrincipalId
    scopes: tuple[str, ...]
    #: The one MCP address the grant is for.
    resource: str
    approved_at: int
    #: Until when the client can go on without being approved again: the latest end of what it holds.
    usable_until: int


def _grant(family: tuple[OAuthGrant, ...], now: int) -> ClientGrant | None:
    usable = [grant for grant in family if grant.usable_at(now)]
    if not usable:
        return None
    # Every family begins with the code the user's answer produced, which records the approval.
    origin = next(grant for grant in family if grant.kind == "code")
    return ClientGrant(
        id=origin.family, client_id=origin.client_id, client_name=str(origin.detail["client_name"]),
        principal_id=origin.principal_id, scopes=usable[-1].scopes, resource=origin.resource,
        approved_at=int(str(origin.detail["approved_at"])), usable_until=max(grant.expires_at for grant in usable),
    )


def _grants(rows: tuple[OAuthGrant, ...], now: int) -> tuple[ClientGrant, ...]:
    """Rows ordered by family, read as one grant per family that can still be used."""
    families = (tuple(members) for _, members in groupby(rows, key=lambda grant: grant.family))
    return tuple(grant for family in families if (grant := _grant(family, now)) is not None)


def client_grants_of(identity: Identity, principal_id: PrincipalId, *, now: int) -> tuple[ClientGrant, ...]:
    """The account's own grants."""
    with identity.store.reading() as view:
        return _grants(view.oauth_grants_of(principal_id), now)


def all_client_grants(identity: Identity, *, now: int) -> tuple[ClientGrant, ...]:
    """Every account's grants, for a system administrator."""
    with identity.store.reading() as view:
        return _grants(view.oauth_grants(), now)


def end_client_grant(identity: Identity, grant_id: str, *, on_behalf_of: PrincipalId | None, now: int) -> None:
    """End the grant and everything issued under it. `on_behalf_of` is the account ending its own; None is
    a system administrator ending any. Another account's grant is refused as one that does not exist is."""
    with identity.store.writing() as change:
        grant = _grant(change.oauth_family(grant_id), now)
        if grant is None or (on_behalf_of is not None and grant.principal_id != on_behalf_of):
            raise IdentityRefused("unknown_grant", "There is no such grant.")
        change.end_oauth_family(grant_id, now)
        record(identity, change, now, GRANT_ENDED, {"grant": grant_id, "account": grant.principal_id})
