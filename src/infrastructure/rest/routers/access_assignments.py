"""Reading who holds which role where, and which roles there are to give."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from src.application.access.default_policies import ROLES
from src.application.access.grants import Grant, current_grants
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.paging import page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import AssignmentPageResponse, RolePageResponse
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._openapi import TAG_ACCESS
from src.infrastructure.rest.routers._paging import PageQuery, row_by_id

router = APIRouter(tags=[TAG_ACCESS])


def _row(grant: Grant) -> dict[str, Any]:
    place = f"{grant.scope.engagement or ''}/{grant.scope.space or ''}"
    return {
        "id": f"{grant.subject_kind}:{grant.subject_id}:{grant.role}:{place}",
        "subject_kind": grant.subject_kind, "subject_id": grant.subject_id, "role": grant.role,
        "engagement": grant.scope.engagement, "space": grant.scope.space, "expires_at": grant.expires_at,
    }


@router.get("/admin/api/access/assignments", response_model=AssignmentPageResponse,
            summary="The role assignments of the places the caller administers")
def list_assignments(
    request: Request, page: PageQuery,
    engagement: str | None = Query(default=None, description="Only assignments on this engagement or its spaces"),
    space: str | None = Query(default=None, description="Only assignments on this space"),
    subject: str | None = Query(default=None, description="Only assignments of this account or group, by id"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Every role assignment that holds now, on a place the caller administers: an admin of this
    engagement is shown the assignments on it and on its spaces; a system administrator is shown all of
    them, those on the whole deployment and on other engagements included. An assignment on a place the
    caller does not administer is absent, not refused."""
    caller = account_caller(request, access)
    of_a_place_they_administer = administers(access, caller, "access_list_assignments")
    with access.accounts.store.reading() as view:
        held = [
            grant for grant in current_grants(view, epoch_seconds())
            if of_a_place_they_administer(view, grant.scope)
            and (engagement is None or grant.scope.engagement == engagement)
            and (space is None or grant.scope.space == space)
            and (subject is None or grant.subject_id == subject)
        ]
    return page_body(page_in_order([_row(grant) for grant in held], key=row_by_id, request=page))


@router.get("/admin/api/access/roles", response_model=RolePageResponse,
            summary="The roles an assignment may name")
def list_roles(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The roles of the policy text in force: the shipped ones and those the deployment defines. Their
    names only — what a role permits is the policy text, which system administrators read."""
    account_caller(request, access)
    rows = [{"id": name, "name": name, "shipped": name in ROLES} for name in access.authorizer.roles]
    return page_body(page_in_order(rows, key=row_by_id, request=page))
