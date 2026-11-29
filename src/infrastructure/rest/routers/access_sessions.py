"""The caller's own sessions: where they are logged in, and ending them from somewhere else."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from src.application.identity.sessions import end_other_sessions, end_session, sessions_of
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import Principal, SessionCredential
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import SessionListResponse
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_SIGN_IN, error_response
from src.infrastructure.rest.routers._paging import PageQuery, row_by_id

router = APIRouter(tags=[TAG_ACCESS_SIGN_IN])


def _this_session(caller: Principal) -> str:
    """The session the request came in on. These operations are performed from a session only."""
    credential = caller.credential
    return credential.session_ref if isinstance(credential, SessionCredential) else ""


@router.get("/api/access/sessions", response_model=SessionListResponse, summary="Where the caller is logged in")
def list_own_sessions(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The caller's sessions that are still good, one per browser, with when each began and was last
    used. A session's `id` is a name for it: nobody can act with it."""
    caller = account_caller(request, access)
    here = _this_session(caller)
    rows = [
        {"id": session.ref, "created_at": session.created_at, "last_seen_at": session.last_seen_at,
         "current": session.ref == here}
        for session in sessions_of(access.accounts, caller.id, now=epoch_seconds())
    ]
    return page_body(page_in_order(rows, key=row_by_id, request=page))


@router.delete("/api/access/sessions/{session_id}", status_code=204,
               responses={404: error_response("No such session")}, summary="End one of the caller's sessions")
def end_own_session(session_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """End the session: the browser that holds it is logged out at its next request. Another account's
    session answers 404, as one that does not exist does."""
    caller = account_caller(request, access)
    if not end_session(access.accounts, session_id, on_behalf_of=caller.id):
        raise ApiError(404, "not_found", "There is no such session.")


@router.delete("/api/access/sessions", status_code=204, summary="End every session of the caller but this one")
def end_own_other_sessions(request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """Log the caller out everywhere else. The session this request came in on stays."""
    caller = account_caller(request, access)
    end_other_sessions(access.accounts, caller.id, keeping=_this_session(caller))
