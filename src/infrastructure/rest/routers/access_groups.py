"""Groups: creating them, and changing who is in one."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from src.application.access.authorization import Permitted
from src.application.identity.accounts import add_member, remove_member
from src.application.identity.context import IdentityRefused
from src.application.identity.groups import (
    Administers,
    GroupListing,
    create_group_as,
    groups_visible_in,
    membership_rule,
)
from src.application.identity.ports import IdentityView
from src.application.operations import CATALOG
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, PrincipalId
from src.domain.operation_resource import Deployment, RepositoryResource, ResourceReference
from src.domain.paging import page_after
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import GroupPageResponse, GroupResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS, error_response

router = APIRouter(tags=[TAG_ACCESS])

_REFUSALS: dict[int | str, dict[str, Any]] = {
    403: error_response("The caller does not administer everything the group holds a role on"),
    404: error_response("No such group or account"),
}


class NewGroup(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    #: `engagement`: a group of the engagement this address serves. `deployment`: for system owners.
    scope: Literal["deployment", "engagement"] = "engagement"


def _caller(request: Request, access: AccessRuntime) -> Principal:
    principal = principal_of(request)
    if access.identity is None or principal is None:
        raise ApiError(
            409, "not_configured", "This backend runs without accounts.",
            NotConfiguredDetails(capability="accounts", remedy="Set auth.mode: required to serve accounts."),
        )
    return principal


def _administers(access: AccessRuntime, principal: Principal, operation_id: str) -> Administers:
    """Whether the caller administers a scope, by the same decision every operation gets. A scope of
    another engagement than the one this address serves cannot be judged here, so only the deployment's
    administration covers it."""
    operation = CATALOG.by_id[operation_id]

    def administers(view: IdentityView, scope: GrantScope) -> bool:
        place: ResourceReference
        if scope.engagement is None or scope.engagement != access.engagement:
            place = Deployment()
        else:
            place = RepositoryResource("engagement", space_id=scope.space)
        return isinstance(access.would_permit_in(view, principal, operation, lambda: place), Permitted)

    return administers


def _group(listing: GroupListing) -> dict[str, Any]:
    return {
        "id": listing.group.id, "name": listing.group.name, "scope": listing.group.scope,
        "engagement": listing.group.engagement,
        "members": [{"account_id": member, "expires_at": ends} for member, ends in listing.members],
        "holds_roles_on": list(listing.holds_roles_on),
    }


@router.get("/admin/api/access/groups", response_model=GroupPageResponse,
            summary="The deployment's groups and this engagement's, with their members")
def list_groups(
    request: Request,
    limit: int | None = Query(default=None, ge=1, description="How many groups on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    _caller(request, access)
    with access.accounts.store.reading() as view:
        listings = groups_visible_in(view, access.engagement, epoch_seconds())
    page = page_after(
        listings, key=lambda listing: (listing.group.name, listing.group.id), limit=limit, cursor=cursor,
    )
    return {
        "items": [_group(listing) for listing in page.items], "next_cursor": page.next_cursor, "total": page.total,
    }


@router.post("/admin/api/access/groups", response_model=GroupResponse, status_code=201, responses=_REFUSALS,
             summary="Create a group of this engagement, or of the deployment")
def create_a_group(
    body: NewGroup, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """An admin of the engagement creates its groups; a deployment group is created by a system owner."""
    caller = _caller(request, access)
    try:
        group = create_group_as(
            access.accounts, name=body.name, scope=body.scope, engagement=access.engagement,
            administers=_administers(access, caller, "access_create_group"),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _group(GroupListing(group, (), ()))


@router.put("/admin/api/access/groups/{group_id}/members/{account_id}", status_code=204, responses=_REFUSALS,
            summary="Put an account into a group")
def add_group_member(
    group_id: str, account_id: str, request: Request,
    expires_at: int | None = Query(default=None, description="When the membership ends, in POSIX seconds"),
    access: AccessRuntime = Depends(access_dependency),
) -> None:
    """The account then holds every role the group holds. The caller must administer everything the group
    holds a role on, and nobody changes their own membership of a deployment group. Repeating it changes
    when the membership ends."""
    caller = _caller(request, access)
    target = PrincipalId(account_id)
    try:
        add_member(
            access.accounts, group_id, target, expires_at=expires_at, now=epoch_seconds(),
            rule=membership_rule(caller.id, target, _administers(access, caller, "access_add_group_member")),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused


@router.delete("/admin/api/access/groups/{group_id}/members/{account_id}", status_code=204, responses=_REFUSALS,
               summary="Take an account out of a group")
def remove_group_member(
    group_id: str, account_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> None:
    """What the account held through the group stops holding at its next request."""
    caller = _caller(request, access)
    target = PrincipalId(account_id)
    try:
        removed = remove_member(
            access.accounts, group_id, target, now=epoch_seconds(),
            rule=membership_rule(caller.id, target, _administers(access, caller, "access_remove_group_member")),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    if not removed:
        raise ApiError(404, "not_found", "The account is not in that group.")
