"""An MCP client's request for access, as the logged-in user reads and answers it."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer, PendingAuthorization
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import OAuthAnswerResponse, OAuthAuthorizationResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_SIGN_IN, error_response

router = APIRouter(tags=[TAG_ACCESS_SIGN_IN])

_GONE: dict[int | str, dict[str, Any]] = {
    404: error_response("No such request is waiting: it was answered, or its ten minutes are over"),
    409: error_response("This deployment has no authorization server for MCP clients"),
}


class Answer(Stated):
    approved: bool


def _server(access: AccessRuntime) -> McpAuthorizationServer:
    if access.oauth is None:
        raise ApiError(
            409, "not_configured", "This deployment has no authorization server for MCP clients.",
            NotConfiguredDetails(
                capability="mcp-oauth", remedy="It is served under auth.transport: https with auth.mcp_oauth on.",
            ),
        )
    return access.oauth


def _waiting(server: McpAuthorizationServer, request_id: str) -> PendingAuthorization:
    pending = server.pending(request_id)
    if pending is None:
        raise ApiError(404, "not_found", "No such request is waiting. Start again from the client.")
    return pending


@router.get("/api/access/oauth/authorizations/{request_id}", response_model=OAuthAuthorizationResponse,
            responses=_GONE, summary="What an MCP client asks to be allowed")
def read_oauth_authorization(
    request_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    account_caller(request, access)
    pending = _waiting(_server(access), request_id)
    return {
        "client_name": pending.client_name, "client_id": pending.client_id,
        "redirect_host": pending.redirect_host, "to_this_machine_only": pending.to_this_machine_only,
        "resource": pending.resource, "scopes": list(pending.scopes),
    }


@router.put("/api/access/oauth/authorizations/{request_id}", response_model=OAuthAnswerResponse,
            responses=_GONE, summary="Allow or refuse what an MCP client asks")
def replace_oauth_authorization(
    request_id: str, body: Answer, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The user's answer, given once, from a browser session: a token cannot approve a client for its owner.

    Approved, the client is given a code for the caller's account, bounded by the scopes shown and by what
    the caller may do. Either way the answer says where the browser goes next."""
    caller = account_caller(request, access)
    onward = _server(access).answer(request_id, caller.id, approved=body.approved)
    if onward is None:
        raise ApiError(404, "not_found", "No such request is waiting. Start again from the client.")
    return {"redirect_to": onward}
