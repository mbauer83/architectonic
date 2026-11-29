"""What MCP clients were allowed to do for an account: one's own grants, and — for a system administrator —
everybody's. Removing a client is ending its grants; there is no client to remove."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from src.application.identity.client_grants import (
    ClientGrant,
    all_client_grants,
    client_grants_of,
    end_client_grant,
)
from src.application.identity.context import IdentityRefused
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import PrincipalId
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import AnyClientGrantListResponse, ClientGrantListResponse
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_TOKENS, error_response
from src.infrastructure.rest.routers._paging import PageQuery, row_by_id

router = APIRouter(tags=[TAG_ACCESS_TOKENS])

_UNKNOWN: dict[int | str, dict[str, Any]] = {404: error_response("No such grant")}


def _grant(grant: ClientGrant) -> dict[str, Any]:
    return {
        "id": grant.id, "client_id": grant.client_id, "client_name": grant.client_name,
        "scopes": list(grant.scopes), "resource": grant.resource, "approved_at": grant.approved_at,
        "usable_until": grant.usable_until,
    }


def _end(access: AccessRuntime, grant_id: str, on_behalf_of: PrincipalId | None) -> None:
    try:
        end_client_grant(access.accounts, grant_id, on_behalf_of=on_behalf_of, now=epoch_seconds())
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused


@router.get("/api/access/oauth/grants", response_model=ClientGrantListResponse,
            summary="The MCP clients the caller has allowed to act for them")
def list_own_client_grants(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Each approval of a client the caller gave that can still be used: the client's name as it was
    shown, the scopes, the MCP address it is for, and until when it can go on without asking again."""
    caller = account_caller(request, access)
    rows = [_grant(grant) for grant in client_grants_of(access.accounts, caller.id, now=epoch_seconds())]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.delete("/api/access/oauth/grants/{grant_id}", status_code=204, responses=_UNKNOWN,
               summary="End one of the caller's grants to an MCP client")
def end_own_client_grant(grant_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """End the grant: the client's tokens are refused from its next request, and it has to be approved
    again. Another account's grant answers 404, as one that does not exist does."""
    _end(access, grant_id, account_caller(request, access).id)


@router.get("/admin/api/access/oauth/grants", response_model=AnyClientGrantListResponse,
            summary="Every account's grants to MCP clients")
def list_all_client_grants(
    request: Request, page: PageQuery,
    account: str | None = Query(default=None, description="Only the grants of this account, by id"),
    client: str | None = Query(default=None, description="Only the grants to this client, by its id"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Every grant that can still be used, with the account it acts for. For system administrators."""
    account_caller(request, access)
    grants = [
        grant for grant in all_client_grants(access.accounts, now=epoch_seconds())
        if (account is None or grant.principal_id == account) and (client is None or grant.client_id == client)
    ]
    with access.accounts.store.reading() as view:
        logins = {grant.principal_id: view.account(grant.principal_id) for grant in grants}
    rows = [
        {**_grant(grant), "account_id": grant.principal_id,
         "account_login": holder.login if (holder := logins[grant.principal_id]) else None}
        for grant in grants
    ]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.delete("/admin/api/access/oauth/grants/{grant_id}", status_code=204, responses=_UNKNOWN,
               summary="End any account's grant to an MCP client")
def end_any_client_grant(grant_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """End the grant, whoever gave it. For system administrators."""
    account_caller(request, access)
    _end(access, grant_id, None)
