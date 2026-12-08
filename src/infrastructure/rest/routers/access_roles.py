"""Role assignments: giving and taking reader, writer and admin, and listing what an account holds."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from src.application.access.decision_log import DecisionFilter, day_of
from src.application.access.grant_projection import grant_as_shown
from src.application.access.grants import Grant
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.groups import group_role_rule
from src.application.identity.roles import assign_role, grants_held_by, remove_role
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope, GrantScopeInvalid
from src.domain.identity.principal import Principal, PrincipalId
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import (
    AccountGrantsResponse,
    DecisionPageResponse,
    ReadCountPageResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._identity_preview import PREVIEW, PREVIEWED, made_or_previewed
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES, error_response

router = APIRouter(tags=[TAG_ACCESS_ROLES])

SubjectKind = Literal["account", "group"]
_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: error_response("No such account or group"),
    422: error_response("No such role, or no such space"),
}
_SPACE = Query(default=None, description="A space of this engagement; omitted, the whole engagement")
_ENDS = Query(default=None, description="When the role stops holding, in POSIX seconds; omitted, it has no end")


def engagement_scope(access: AccessRuntime, space: str | None, *, giving: bool = False) -> GrantScope:
    """The scope a role route addresses. A role is given only on a space the engagement declares: one on
    a name nobody declared would read as access and reach nothing. Taking a role away needs no such
    check — a space that was removed must not keep its assignments."""
    try:
        scope = GrantScope(engagement=access.engagement or "", space=space)
    except GrantScopeInvalid as invalid:
        raise ApiError(422, "bad_request", str(invalid)) from invalid
    declared = access.declared_spaces()
    if giving and space is not None and declared is not None and space not in declared:
        named = ", ".join(sorted(declared)) or "none"
        raise ApiError(
            422, "validation_error", f"This engagement has no space {space!r}. Its spaces: {named}.",
            ValidationErrorDetails(field_errors=[FieldError(field="space", message="No such space.")]),
        )
    return scope


def giving_a_role(
    access: AccessRuntime, grant: Grant, caller: Principal, operation_id: str,
) -> Callable[[Identity], None]:
    def give(identity: Identity) -> None:
        try:
            assign_role(
                identity, grant, actor=caller.id, now=epoch_seconds(), roles=access.authorizer.roles,
                rule=group_role_rule(administers(access, caller, operation_id)),
            )
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused

    return give


def taking_a_role(grant: Grant, actor: str) -> Callable[[Identity], None]:
    def take(identity: Identity) -> None:
        if not remove_role(identity, grant, actor=actor, now=epoch_seconds()):
            raise ApiError(404, "not_found", "The subject does not hold that role there.")

    return take


def _named(verb: str, grant: Grant) -> str:
    """Which change a preview's digest is of."""
    return f"{verb} {grant.subject_kind} {grant.subject_id} {grant.role} on {grant.scope.text} until {grant.expires_at}"


@router.put("/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
            responses={**_REFUSALS, **PREVIEWED}, summary="Give a role on this engagement, or on one of its spaces")
def assign_engagement_role(  # noqa: PLR0913 - the subject, the role and where, each in the address
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request,
    space: str | None = _SPACE, expires_at: int | None = _ENDS, preview: bool = PREVIEW,
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Give an account or a group reader, writer or admin on the engagement this address serves.

    For an admin of the engagement and for system administrators. Repeating it changes when the role ends.
    """
    caller = account_caller(request, access)
    grant = Grant(subject_kind, subject_id, role, engagement_scope(access, space, giving=True), expires_at)
    give = giving_a_role(access, grant, caller, "access_assign_engagement_role")
    return made_or_previewed(access, give, preview=preview, named=_named("give", grant))


@router.delete("/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
               responses={404: error_response("The subject does not hold that role there"), **PREVIEWED},
               summary="Take a role on this engagement away")
def remove_engagement_role(  # noqa: PLR0913 - the subject, the role and where, each in the address
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request, space: str | None = _SPACE,
    preview: bool = PREVIEW, access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Take the role away. It stops holding at the next request."""
    actor = account_caller(request, access).id
    grant = Grant(subject_kind, subject_id, role, engagement_scope(access, space))
    return made_or_previewed(access, taking_a_role(grant, actor), preview=preview, named=_named("take", grant))


@router.put("/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
            responses={**_REFUSALS, **PREVIEWED}, summary="Give a role in every engagement")
def assign_deployment_role(  # noqa: PLR0913 - the subject and the role, each in the address
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request, expires_at: int | None = _ENDS,
    preview: bool = PREVIEW, access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Give an account or a group a role on every engagement of the deployment. For system administrators."""
    caller = account_caller(request, access)
    grant = Grant(subject_kind, subject_id, role, DEPLOYMENT_SCOPE, expires_at)
    give = giving_a_role(access, grant, caller, "access_assign_deployment_role")
    return made_or_previewed(access, give, preview=preview, named=_named("give", grant))


@router.delete("/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", status_code=204,
               responses={404: error_response("The subject does not hold that role there"), **PREVIEWED},
               summary="Take a role in every engagement away")
def remove_deployment_role(
    subject_kind: SubjectKind, subject_id: str, role: str, request: Request, preview: bool = PREVIEW,
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Take the role away. For system administrators."""
    actor = account_caller(request, access).id
    grant = Grant(subject_kind, subject_id, role, DEPLOYMENT_SCOPE)
    return made_or_previewed(access, taking_a_role(grant, actor), preview=preview, named=_named("take", grant))


@router.get("/admin/api/access/accounts/{account_id}/grants", response_model=AccountGrantsResponse,
            summary="Everything an account reaches anything through")
def list_account_grants(
    account_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The account's roles, the roles of the groups it is in, and its working tokens with their scope and
    expiry — one answer to "what can this account do, and through what". For system administrators."""
    account_caller(request, access)
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        if view.account(PrincipalId(account_id)) is None:
            raise ApiError(404, "not_found", "There is no such account.")
        held = grants_held_by(view, PrincipalId(account_id), now)
    return {
        "system_administrator": held.system_administrator,
        "direct": [grant_as_shown(grant) for grant in held.direct],
        "through_groups": [grant_as_shown(grant) for grant in held.through_groups],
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
def list_decisions(  # noqa: PLR0913 - one parameter for each thing the log is narrowed by
    request: Request,
    limit: int | None = Query(default=None, ge=1, description="How many decisions on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    principal: str | None = Query(default=None, description="Only decisions about this account, by id"),
    outcome: Literal["allow", "deny"] | None = Query(default=None, description="Only allowed, or only refused"),
    operation: str | None = Query(default=None, description="Only decisions on this operation, by id"),
    engagement: str | None = Query(default=None, description="Only decisions about this engagement"),
    since: int | None = Query(default=None, ge=0, alias="from", description="From this POSIX second on"),
    until: int | None = Query(default=None, ge=0, alias="to", description="Before this POSIX second"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Who was allowed or refused what. Personal data: for system administrators only.

    `total` counts the decisions asked for. Each carries the login of its account and the name of the
    token it came by, as they are now — null for an account that was purged or a token that is gone.
    """
    account_caller(request, access)
    log = access.decision_log
    if log is None:
        return {"items": [], "next_cursor": None, "total": 0}
    only = DecisionFilter(
        principal_id=principal, outcome=outcome, operation_id=operation, engagement=engagement, since=since,
        until=until,
    )
    page = log.decisions(limit=limit, cursor=cursor, only=only)
    with access.accounts.store.reading() as view:
        logins = {
            who: account.login if (account := view.account(PrincipalId(who))) is not None else None
            for who in {entry.principal_id for entry in page.items}
        }
        tokens = {
            token_id: token.name if (token := view.token(token_id)) is not None else None
            for token_id in {entry.token_id for entry in page.items if entry.token_id is not None}
        }
    return {
        "items": [
            {
                "entry_id": entry.entry_id, "at": entry.at, "principal_id": entry.principal_id,
                "token_id": entry.token_id,
                "principal_login": logins[entry.principal_id],
                "token_name": tokens[entry.token_id] if entry.token_id is not None else None,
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
    principal: str | None = Query(default=None, description="Only the reads of this account, by id"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Allowed reads are counted, not listed. Personal data: for system administrators only. `total`
    counts the counts asked for."""
    account_caller(request, access)
    log = access.decision_log
    if log is None:
        return {"items": [], "next_cursor": None, "total": 0}
    page = log.read_counts(
        since_day=day_of(epoch_seconds()) - (days - 1) * 86400, limit=limit, cursor=cursor, principal_id=principal,
    )
    return {
        "items": [
            {"day": count.day, "principal_id": count.principal_id, "resource": count.resource, "count": count.count}
            for count in page.items
        ],
        "next_cursor": page.next_cursor,
        "total": page.total,
    }
