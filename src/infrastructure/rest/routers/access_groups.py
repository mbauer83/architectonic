"""Groups: creating them, and changing who is in one."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import Field

from src.application.identity.accounts import add_member, remove_member
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.group_changes import remove_group_as, rename_group_as
from src.application.identity.groups import (
    GroupListing,
    create_group_as,
    groups_listed,
    membership_rule,
)
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import Principal, PrincipalId
from src.domain.paging import page_after
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import GroupPageResponse, GroupResponse
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._account_listing import mentions
from src.infrastructure.rest.routers._identity_preview import PREVIEW, PREVIEWED, made_or_previewed, previewed
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES, error_response

router = APIRouter(tags=[TAG_ACCESS_ROLES])

_REFUSALS: dict[int | str, dict[str, Any]] = {
    403: error_response("The caller does not administer everything the group holds a role on"),
    404: error_response("No such group or account"),
}


class NewGroup(Stated):
    name: str = Field(min_length=1, max_length=128)
    #: `engagement`: a group of the engagement this address serves. `deployment`: for system administrators.
    scope: Literal["deployment", "engagement"] = "engagement"


def _group(listing: GroupListing) -> dict[str, Any]:
    return {
        "id": listing.group.id, "name": listing.group.name, "scope": listing.group.scope,
        "engagement": listing.group.engagement,
        "members": [{"account_id": member, "expires_at": ends} for member, ends in listing.members],
        "holds_roles_on": list(listing.holds_roles_on),
        "deactivated": {"engagement": listing.group.engagement, "since": listing.deactivated_since}
        if listing.deactivated_since is not None else None,
    }


@router.get("/admin/api/access/groups", response_model=GroupPageResponse,
            summary="The groups, with their members and what they hold roles on")
def list_groups(
    request: Request,
    limit: int | None = Query(default=None, ge=1, description="How many groups on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    q: str | None = Query(default=None, max_length=200, description="Part of a group's name"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Every group, by name, for whoever administers the engagement this address serves or the
    deployment. `total` counts the groups asked for."""
    account_caller(request, access)
    with access.accounts.store.reading() as view:
        listings = [listing for listing in groups_listed(view, epoch_seconds()) if mentions(q, listing.group.name)]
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
    """An admin of the engagement creates its groups; a deployment group is created by a system administrator."""
    caller = account_caller(request, access)
    try:
        group = create_group_as(
            access.accounts, name=body.name, scope=body.scope, engagement=access.engagement,
            administers=administers(access, caller, "access_create_group"),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _group(GroupListing(group, (), ()))


def adding_a_member(
    access: AccessRuntime, caller: Principal, group_id: str, account_id: str, expires_at: int | None,
) -> Callable[[Identity], None]:
    def add(identity: Identity) -> None:
        try:
            add_member(
                identity, group_id, PrincipalId(account_id), expires_at=expires_at, now=epoch_seconds(),
                rule=membership_rule(administers(access, caller, "access_add_group_member")),
            )
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused

    return add


def removing_a_member(
    access: AccessRuntime, caller: Principal, group_id: str, account_id: str,
) -> Callable[[Identity], None]:
    def remove(identity: Identity) -> None:
        try:
            removed = remove_member(
                identity, group_id, PrincipalId(account_id), now=epoch_seconds(),
                rule=membership_rule(administers(access, caller, "access_remove_group_member")),
            )
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused
        if not removed:
            raise ApiError(404, "not_found", "The account is not in that group.")

    return remove


@router.put("/admin/api/access/groups/{group_id}/members/{account_id}", status_code=204,
            responses={**_REFUSALS, **PREVIEWED}, summary="Put an account into a group")
def add_group_member(  # noqa: PLR0913 - the group and the account in the address, and how it is asked
    group_id: str, account_id: str, request: Request,
    expires_at: int | None = Query(default=None, description="When the membership ends, in POSIX seconds"),
    preview: bool = PREVIEW, access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """The account then holds every role the group holds. The caller must administer everything the group
    holds a role on. Repeating it changes when the membership ends."""
    caller = account_caller(request, access)
    add = adding_a_member(access, caller, group_id, account_id, expires_at)
    named = f"add {account_id} to {group_id} until {expires_at}"
    return made_or_previewed(access, add, preview=preview, named=named)


@router.delete("/admin/api/access/groups/{group_id}/members/{account_id}", status_code=204,
               responses={**_REFUSALS, **PREVIEWED}, summary="Take an account out of a group")
def remove_group_member(
    group_id: str, account_id: str, request: Request, preview: bool = PREVIEW,
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """What the account held through the group stops holding at its next request."""
    caller = account_caller(request, access)
    remove = removing_a_member(access, caller, group_id, account_id)
    return made_or_previewed(access, remove, preview=preview, named=f"remove {account_id} from {group_id}")


class GroupChange(Stated):
    name: str = Field(min_length=1, max_length=128)


def _mapped(access: AccessRuntime) -> frozenset[str]:
    """The names of local groups the settings place accounts from the identity provider in."""
    return frozenset(local for _at_the_provider, local in access.settings.oidc_group_mapping)


@router.patch("/admin/api/access/groups/{group_id}", response_model=GroupResponse,
              responses={**_REFUSALS, 409: error_response("The settings name this group"),
                         422: error_response("The name is taken, or is one the settings name")},
              summary="Rename a group")
def rename_a_group(
    group_id: str, body: GroupChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Give the group another name. Who is in it and what it holds stay as they are. A group the settings
    place accounts from the identity provider in is found by its name, and is not renamed."""
    caller = account_caller(request, access)
    try:
        rename_group_as(
            access.accounts, group_id, body.name, mapped=_mapped(access),
            administers=administers(access, caller, "access_update_group"),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    with access.accounts.store.reading() as view:
        [renamed] = [listing for listing in groups_listed(view, epoch_seconds()) if listing.group.id == group_id]
    return _group(renamed)


@router.delete("/admin/api/access/groups/{group_id}", status_code=204,
               responses={**_REFUSALS, **PREVIEWED,
                          409: error_response("The group holds a role, the settings name it, or the preview is stale")},
               summary="Remove a group")
def remove_a_group(
    group_id: str, request: Request, preview: bool = PREVIEW,
    expected_digest: str | None = Query(
        default=None, max_length=64,
        description="The digest of the preview that was shown: removes the group with the roles it holds",
    ),
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Remove the group and who is in it.

    A group that holds a role is not removed by this alone: its members would lose what they hold
    through it. Ask with `preview=true` to be shown what they would lose, then again with that preview's
    `expected_digest`: the group goes with its roles if removing it would still change exactly that.
    """
    caller = account_caller(request, access)

    def removing(*, with_its_roles: bool) -> Callable[[Identity], None]:
        def remove(identity: Identity) -> None:
            try:
                remove_group_as(
                    identity, group_id, mapped=_mapped(access), actor=caller.id, now=epoch_seconds(),
                    administers=administers(access, caller, "access_delete_group"), with_its_roles=with_its_roles,
                )
            except IdentityRefused as refused:
                raise identity_refusal(refused) from refused

        return remove

    named = f"remove group {group_id}"
    if preview:
        return made_or_previewed(access, removing(with_its_roles=True), preview=True, named=named)
    if expected_digest is None:
        return made_or_previewed(access, removing(with_its_roles=False), preview=False, named=named)
    if previewed(access, removing(with_its_roles=True), named=named)["digest"] != expected_digest:
        raise ApiError(
            409, "conflict",
            "Removing this group would no longer change what you were shown. Look at the preview again.",
        )
    return made_or_previewed(access, removing(with_its_roles=True), preview=False, named=named)
