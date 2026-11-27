"""Role assignments: giving and taking reader, writer and admin, and listing what an account holds."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from src.application.access.decision_log import day_of
from src.application.access.grants import Grant
from src.application.identity.context import IdentityRefused
from src.application.identity.roles import assign_role, grants_held_by, remove_role
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope, GrantScopeInvalid
from src.domain.identity.principal import PrincipalId
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import (
    AccountGrantsResponse,
    DecisionPageResponse,
    ReadCountPageResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS, error_response

router = APIRouter(tags=[TAG_ACCESS])

SubjectKind = Literal["account", "group"]
_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: error_response("No such account or group"),
    422: error_response("No such role, or a group that may not hold a role on this scope"),
}
_SPACE = Query(default=None, description="A space of this engagement; omitted, the whole engagement")
_ENDS = Query(default=None, description="When the role stops holding, in POSIX seconds; omitted, it has no end")


def _actor(request: Request, access: AccessRuntime) -> str:
    principal = principal_of(request)
    if access.identity is None or principal is None:
        raise ApiError(
            409, "not_configured", "This backend runs without accounts.",
            NotConfiguredDetails(capability="accounts", remedy="Set auth.mode: required to serve accounts."),
        )
    return principal.id


def _engagement_scope(access: AccessRuntime, space: str | None) -> GrantScope:
    try:
        return GrantScope(engagement=access.engagement or "", space=space)
    except GrantScopeInvalid as invalid:
        raise ApiError(422, "bad_request", str(invalid)) from invalid


def _give(access: AccessRuntime, grant: Grant, actor: str) -> None:
    try:
        assign_role(access.accounts, grant, actor=actor, now=epoch_seconds())
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused


def _take(access: AccessRuntime, grant: Grant, actor: str) -> None:
    if not remove_role(access.accounts, grant, actor=actor, now=epoch_seconds()):
        raise ApiError(404, "not_found", "The subject does not hold that role there.")


@router.put("/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
            responses=_REFUSALS, summary="Give a role on this engagement, or on one of its spaces")
def assign_engagement_role(
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request,
    space: str | None = _SPACE, expires_at: int | None = _ENDS,
    access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Give an account or a group reader, writer or admin on the engagement this address serves.

    For an admin of the engagement and for system owners. Repeating it changes when the role ends.
    """
    actor = _actor(request, access)
    _give(access, Grant(subject_kind, subject_id, role, _engagement_scope(access, space), expires_at), actor)


@router.delete("/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
               responses={404: error_response("The subject does not hold that role there")},
               summary="Take a role on this engagement away")
def remove_engagement_role(
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request, space: str | None = _SPACE,
    access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Take the role away. It stops holding at the next request."""
    actor = _actor(request, access)
    _take(access, Grant(subject_kind, subject_id, role, _engagement_scope(access, space)), actor)


@router.put("/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
            responses=_REFUSALS, summary="Give a role on the whole deployment")
def assign_deployment_role(
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request, expires_at: int | None = _ENDS,
    access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Give an account or a group a role on every engagement of the deployment. For system owners."""
    actor = _actor(request, access)
    _give(access, Grant(subject_kind, subject_id, role, DEPLOYMENT_SCOPE, expires_at), actor)


@router.delete("/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
               responses={404: error_response("The subject does not hold that role there")},
               summary="Take a role on the whole deployment away")
def remove_deployment_role(
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request,
    access: AccessRuntime = Depends(access_dependency),
) -> None:
    """Take the role away. For system owners."""
    actor = _actor(request, access)
    _take(access, Grant(subject_kind, subject_id, role, DEPLOYMENT_SCOPE), actor)


def _grant(grant: Grant) -> dict[str, Any]:
    return {
        "subject_kind": grant.subject_kind, "subject_id": grant.subject_id, "role": grant.role,
        "engagement": grant.scope.engagement, "space": grant.scope.space, "expires_at": grant.expires_at,
    }


@router.get("/admin/api/access/accounts/{account_id}/grants", response_model=AccountGrantsResponse,
            summary="Everything an account reaches anything through")
def list_account_grants(
    account_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The account's roles, the roles of the groups it is in, and its working tokens with their scope and
    expiry — one answer to "what can this account do, and through what". For system owners."""
    _actor(request, access)
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        if view.account(PrincipalId(account_id)) is None:
            raise ApiError(404, "not_found", "There is no such account.")
        held = grants_held_by(view, PrincipalId(account_id), now)
    return {
        "system_owner": held.system_owner,
        "direct": [_grant(grant) for grant in held.direct],
        "through_groups": [_grant(grant) for grant in held.through_groups],
        "groups": list(held.groups),
        "tokens": [
            {
                "id": token.id, "name": token.name, "expires_at": token.expires_at,
                "scope": {
                    "engagements": sorted(token.scope.engagements), "write": token.scope.write,
                    "spaces": sorted(token.scope.spaces), "assurance": token.scope.assurance,
                    "destructive": token.scope.destructive,
                },
            }
            for token in held.tokens
        ],
    }


@router.get("/admin/api/access/decisions", response_model=DecisionPageResponse,
            summary="The decision log: every write, administration and refusal, newest first")
def list_decisions(
    request: Request,
    limit: int | None = Query(default=None, ge=1, description="How many decisions on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Who was allowed or refused what. Personal data: for system owners only."""
    _actor(request, access)
    log = access.decision_log
    if log is None:
        return {"items": [], "next_cursor": None, "total": 0}
    page = log.decisions(limit=limit, cursor=cursor)
    return {
        "items": [
            {
                "at": entry.at, "principal_id": entry.principal_id, "token_id": entry.token_id,
                "operation_id": entry.operation_id, "action": entry.action, "resource": entry.resource,
                "outcome": entry.outcome, "reason": entry.reason, "determining": list(entry.determining),
            }
            for entry in page.items
        ],
        "next_cursor": page.next_cursor,
        "total": page.total,
    }


@router.get("/admin/api/access/read-counts", response_model=ReadCountPageResponse,
            summary="How much each principal read of what, per day")
def list_read_counts(
    request: Request,
    days: int = Query(default=7, ge=1, le=366, description="How many days, counted back from today"),
    limit: int | None = Query(default=None, ge=1, description="How many counts on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Allowed reads are counted, not listed. Personal data: for system owners only."""
    _actor(request, access)
    log = access.decision_log
    if log is None:
        return {"items": [], "next_cursor": None, "total": 0}
    page = log.read_counts(since_day=day_of(epoch_seconds()) - (days - 1) * 86400, limit=limit, cursor=cursor)
    return {
        "items": [
            {"day": count.day, "principal_id": count.principal_id, "resource": count.resource, "count": count.count}
            for count in page.items
        ],
        "next_cursor": page.next_cursor,
        "total": page.total,
    }
