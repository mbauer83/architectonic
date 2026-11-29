"""Spaces: the named parts of the deployment's content that roles are given on.

Kept in the access store and made by system administrators. A space says what it holds — content groups of
engagements, or whole engagements — and no repository is read or written by any of this.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field

from src.application.access.grants import current_grants
from src.application.identity.context import IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import Space, SpaceMember
from src.application.identity.spaces import change_space, create_space, delete_space
from src.domain.clock import epoch_seconds
from src.domain.paging import page_after
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import SpacePageResponse, SpaceResponse
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY, error_response

router = APIRouter(tags=[TAG_ACCESS_POLICY])

_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: error_response("No such space"),
    409: error_response("A space of that name exists, a group is in another space, or roles are assigned on it"),
}


class Member(Stated):
    """A content group of an engagement — `kind` and `group` together — or, with neither, the engagement."""

    engagement: str = Field(min_length=1, max_length=128)
    kind: Literal["entity", "diagram", "document"] | None = None
    group: str | None = Field(default=None, min_length=1, max_length=128)

    def as_member(self) -> SpaceMember:
        return SpaceMember(self.engagement, self.kind or "", self.group or "")


class NewSpace(Stated):
    name: str = Field(min_length=1, max_length=63)
    description: str = Field(default="", max_length=1024)
    members: list[Member] = Field(default_factory=list, max_length=2000)


class SpaceChange(Stated):
    """What is stated is changed; `members`, where stated, replaces everything the space holds."""

    name: str | None = Field(default=None, min_length=1, max_length=63)
    description: str | None = Field(default=None, max_length=1024)
    members: list[Member] | None = Field(default=None, max_length=2000)


def _shown(view: IdentityView, space: Space) -> dict[str, Any]:
    named = sum(1 for grant in current_grants(view, epoch_seconds()) if grant.scope.space == space.name)
    return {
        "id": space.id, "name": space.name, "description": space.description,
        "members": [
            {"engagement": member.engagement, "kind": member.kind or None, "group": member.group or None}
            for member in view.space_members(space.id)
        ],
        "roles_assigned": named,
    }


def _one(access: AccessRuntime, space: Space) -> dict[str, Any]:
    with access.accounts.store.reading() as view:
        return _shown(view, space)


@router.get("/admin/api/spaces", response_model=SpacePageResponse, summary="The spaces, with what each holds")
def list_spaces(
    request: Request,
    limit: int | None = Query(default=None, ge=1, description="How many spaces on this page"),
    cursor: str | None = Query(default=None, description="The `next_cursor` of the page before this one"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    account_caller(request, access)
    with access.accounts.store.reading() as view:
        page = page_after(view.spaces(), key=lambda space: (space.name, space.id), limit=limit, cursor=cursor)
        items = [_shown(view, space) for space in page.items]
    return {"items": items, "next_cursor": page.next_cursor, "total": page.total}


@router.post("/admin/api/spaces", response_model=SpaceResponse, status_code=201, responses=_REFUSALS,
             summary="Create a space")
def create_a_space(
    body: NewSpace, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """A content group is in one space at most: naming one that another space holds is refused, and
    nothing is made."""
    caller = account_caller(request, access)
    try:
        space = create_space(
            access.accounts, name=body.name, description=body.description,
            members=[member.as_member() for member in body.members], actor=caller.id,
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _one(access, space)


@router.patch("/admin/api/spaces/{space_id}", response_model=SpaceResponse, responses=_REFUSALS,
              summary="Rename a space, describe it, or replace what it holds")
def change_a_space(
    space_id: str, body: SpaceChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """A space that roles are assigned on keeps its name. What it holds may change, and whoever holds a
    role on it reads and writes accordingly from their next request."""
    caller = account_caller(request, access)
    members = None if body.members is None else [member.as_member() for member in body.members]
    try:
        space = change_space(
            access.accounts, space_id, name=body.name, description=body.description, members=members,
            actor=caller.id,
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _one(access, space)


@router.delete("/admin/api/spaces/{space_id}", status_code=204, responses=_REFUSALS, summary="Remove a space")
def remove_a_space(space_id: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> None:
    """The content stays where it is filed. Refused while a role is assigned on the space."""
    caller = account_caller(request, access)
    try:
        delete_space(access.accounts, space_id, actor=caller.id)
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
