"""Personal access tokens: a user's own, and — for a system administrator — everybody's."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from src.application.identity.client_configuration import EngagementAddress, client_snippets
from src.application.identity.context import IdentityRefused
from src.application.identity.tokens import (
    TokenListing,
    acknowledge_new_addresses,
    all_tokens,
    mint_token,
    revoke_token,
    tokens_of,
)
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.token_scope import TokenScope
from src.domain.paging import page_in_order
from src.infrastructure.identity.mcp_oauth import engagement_path
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import (
    AllTokensResponse,
    ClientConfigurationResponse,
    MintedTokenResponse,
    TokenListResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_TOKENS, error_response
from src.infrastructure.rest.routers._paging import PageQuery, row_by_id

router = APIRouter(tags=[TAG_ACCESS_TOKENS])

_NO_ACCOUNTS: dict[int | str, dict[str, Any]] = {409: error_response("This backend runs without accounts")}


class TokenRequest(Stated):
    """What a new token may reach. Everything beyond reading one engagement is asked for explicitly."""

    name: str = Field(min_length=1, max_length=120)
    #: Omitted: the engagement this address serves, and only that one.
    engagements: list[str] | None = Field(default=None, max_length=64)
    #: Omitted or empty: not narrowed to spaces (`TokenScope.admits_space`).
    spaces: list[str] = Field(default_factory=list, max_length=256)
    write: bool = False
    assurance: bool = False
    destructive: bool = False
    #: Omitted: the deployment's default lifetime.
    lifetime_days: int | None = None


def _token(listing: TokenListing) -> dict[str, Any]:
    record = listing.record
    return {
        "id": record.id,
        "name": record.name,
        "scope": {
            "engagements": sorted(record.scope.engagements), "write": record.scope.write,
            "spaces": sorted(record.scope.spaces), "assurance": record.scope.assurance,
            "destructive": record.scope.destructive,
        },
        "created_at": record.created_at,
        "expires_at": record.expires_at,
        "revoked_at": record.revoked_at,
        "last_used_at": record.last_used_at,
        "last_address": record.last_source,
        "used_from_a_new_address": listing.used_from_a_new_address,
        "addresses": [
            {"address": source.source, "first_seen_at": source.first_seen_at, "flagged": source.flagged}
            for source in listing.sources
        ],
    }


@router.get("/api/access/tokens", response_model=TokenListResponse, responses=_NO_ACCOUNTS,
            summary="The caller's own tokens")
def list_own_tokens(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The caller's tokens, one page at a time by id, with when and from where each was last used."""
    caller = account_caller(request, access)
    rows = [_token(listing) for listing in tokens_of(access.accounts, caller.id)]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.post("/api/access/tokens", response_model=MintedTokenResponse, status_code=201, responses=_NO_ACCOUNTS,
             summary="Make a token")
def create_token(
    body: TokenRequest, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """A new token for the caller. Without further choices it reads one engagement for the default lifetime.

    The answer carries the token itself, once. Keep it in an environment variable or a file readable only
    by you; never in a project file.
    """
    caller = account_caller(request, access)
    engagements = body.engagements if body.engagements is not None else [access.engagement or ""]
    try:
        scope = TokenScope(
            engagements=frozenset(engagements), write=body.write, spaces=frozenset(body.spaces),
            assurance=body.assurance, destructive=body.destructive,
        )
        minted = mint_token(
            access.accounts, caller.id, name=body.name, scope=scope, lifetime_days=body.lifetime_days,
            now=epoch_seconds(),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    except ValueError as invalid:
        raise ApiError(422, "bad_request", str(invalid)) from invalid
    return {"token": minted.text, "record": _token(TokenListing(minted.record, ()))}


@router.get("/api/access/tokens/{token_id}/client-configuration", response_model=ClientConfigurationResponse,
            responses={404: error_response("No such token")}, summary="Ready-made client configuration for a token")
def read_token_client_configuration(
    token_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """MCP client configuration (over HTTP and through the stdio bridge) and a REST example for the token.

    None of it contains the token: it is read from an environment variable or a file on its owner's machine.
    """
    caller = account_caller(request, access)
    with access.accounts.store.reading() as view:
        token = view.token(token_id)
    if token is None or token.principal_id != caller.id:
        raise ApiError(404, "not_found", "There is no such token.")
    origin = access.settings.public_origin or str(request.base_url).rstrip("/")
    return {"snippets": [
        {"id": snippet.id, "title": snippet.title, "language": snippet.language, "text": snippet.text}
        for snippet in client_snippets(origin, token.scope, engagements=_addressed(origin, token.scope, access))
    ]}


def _addressed(origin: str, scope: TokenScope, access: AccessRuntime) -> tuple[EngagementAddress, ...] | None:
    """The engagements a token's configuration addresses one by one: those it names among the ones this
    deployment serves, where it serves more than one. A deployment of one engagement is reached at its
    origin, and its configuration stays as it was."""
    served = {engagement.name for engagement in _served.served()}
    if len(served) < 2:
        return None
    return tuple(
        EngagementAddress(name, origin + engagement_path(name))
        for name in sorted(scope.engagements & served)
    )


@router.delete("/api/access/tokens/{token_id}", status_code=204, responses={404: error_response("No such token")},
               summary="Revoke one of the caller's tokens")
def revoke_own_token(token_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """Revoke the token. It is refused from the next request on. Another account's token answers 404."""
    caller = account_caller(request, access)
    try:
        revoke_token(access.accounts, token_id, on_behalf_of=caller.id, now=epoch_seconds())
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused


@router.put("/api/access/tokens/{token_id}/addresses-seen", status_code=204,
             responses={404: error_response("No such token")}, summary="Mark a token's new addresses as seen")
def acknowledge_token_addresses(
    token_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """The caller has seen that the token was used from a new address; stop flagging it."""
    caller = account_caller(request, access)
    try:
        acknowledge_new_addresses(access.accounts, token_id, owner=caller.id)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused


@router.get("/admin/api/access/tokens", response_model=AllTokensResponse, responses=_NO_ACCOUNTS,
            summary="Every account's tokens")
def list_all_tokens(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Every account's tokens, one page at a time by id, with their owners. For system administrators."""
    account_caller(request, access)
    listings = all_tokens(access.accounts)
    with access.accounts.store.reading() as view:
        logins = {listing.record.principal_id: view.account(listing.record.principal_id) for listing in listings}
    rows = [
        {
            **_token(listing),
            "owner_id": listing.record.principal_id,
            "owner_login": account.login if (account := logins[listing.record.principal_id]) else None,
        }
        for listing in listings
    ]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.delete("/admin/api/access/tokens/{token_id}", status_code=204,
               responses={404: error_response("No such token")}, summary="Revoke any account's token")
def revoke_any_token(token_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """Revoke the token, whoever it belongs to. For system administrators."""
    account_caller(request, access)
    try:
        revoke_token(access.accounts, token_id, on_behalf_of=None, now=epoch_seconds())
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
