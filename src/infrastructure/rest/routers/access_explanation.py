"""What an account may do in a place, and why — the question behind every cell of the grid.

About the caller, anyone logged in may ask, and is answered under their own credential. About someone
else (`subject`), only who administers the place may ask: the answer shows that person's roles, as the
list of assignments does. Either way the answer is the scope mask's — the grid a page draws — for one
cell with what decided it, or for the whole place; and who may give roles there, so a refusal says whom
to ask.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from src.application.access.explanation import decided_cell, grants_about
from src.application.access.scope_mask import MASK_ACTIONS, Cell, ScopeMask, cell_key
from src.application.identity.system_administrators import system_administrators
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import GrantScope, GrantScopeInvalid
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential
from src.domain.repository.artifact_location import ArtifactKindName
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import AccessExplanationResponse
from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._grant_rows import grant_as_shown
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES, error_response

router = APIRouter(tags=[TAG_ACCESS_ROLES])

#: Who may give roles in a place is who may perform this there.
_GIVES_ROLES = "access_assign_engagement_role"
#: Who may read another account's explanation: whoever reads the assignments of the place.
_READS_ROLES = "access_list_assignments"


def _place(access: AccessRuntime, engagement: str | None, space: str | None) -> GrantScope:
    if engagement is not None and engagement != access.engagement:
        raise ApiError(422, "bad_request", "Ask about an engagement at its own address.")
    try:
        return GrantScope(access.engagement or "", space)
    except GrantScopeInvalid as invalid:
        raise ApiError(422, "bad_request", str(invalid)) from invalid


def _about(access: AccessRuntime, caller: Principal, subject: str | None, place: GrantScope) -> Principal:
    """The principal explained: the caller as they asked, or the subject as in a session of their own."""
    if subject is None:
        return caller
    with access.accounts.store.reading() as view:
        if not administers(access, caller, _READS_ROLES)(view, place):
            message = "Only someone who administers this place may ask about another account."
            raise ApiError(403, "forbidden", message, DenialDetails(reason_code="not_permitted"))
        known = view.account(PrincipalId(subject))
    if known is None or known.login is None:
        raise ApiError(404, "not_found", "There is no such account.")
    return Principal(known.id, SessionCredential(""))


def _named(access: AccessRuntime, principal_id: PrincipalId) -> dict[str, Any]:
    with access.accounts.store.reading() as view:
        account = view.account(principal_id)
    return {
        "id": principal_id, "login": account.login if account else str(principal_id),
        "display_name": account.display_name if account else None,
    }


def _administrators(access: AccessRuntime, place: GrantScope) -> list[dict[str, Any]]:
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        owners = system_administrators(view, now)
        return [
            {"id": account.id, "login": account.login, "display_name": account.display_name,
             "system_administrator": account.id in owners}
            for account in view.accounts()
            if account.login is not None and account.usable_at(now)
            and administers(access, Principal(account.id, SessionCredential("")), _GIVES_ROLES)(view, place)
        ]


def _grid(mask: ScopeMask, cells: tuple[Cell, ...], place: GrantScope) -> list[dict[str, Any]]:
    here = [cell for cell in cells if cell.repository == place.engagement
            and (place.space is None or cell.space == place.space)]
    return [
        {"repository": cell.repository, "space": cell.space, "kind": cell.kind, "type": cell.artifact_type,
         "read": mask.permits("read", cell), "write": mask.permits("write", cell)}
        for cell in sorted(here, key=cell_key)
    ]


@router.get("/api/access/explanation", response_model=AccessExplanationResponse,
            responses={403: error_response("Only who administers the place may ask about another account"),
                       404: error_response("No such account")},
            summary="What an account may do in a place, and why")
def read_access_explanation(  # noqa: PLR0913 - one parameter for each part of the question
    request: Request,
    action: Literal["read", "write"] | None = Query(default=None, description="Only this action; both if omitted"),
    engagement: str | None = Query(default=None, description="The engagement this address serves, if stated"),
    space: str | None = Query(default=None, max_length=200, description="A space of it; the whole if omitted"),
    kind: ArtifactKindName | None = Query(default=None, description="A kind of artifact; the place's grid if omitted"),
    subject: str | None = Query(default=None, description="Another account, by id; the caller if omitted"),
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """With `kind`: whether the account may read and write that kind there, the policies and roles that
    decided, its roles that reach into the place, and who may give roles there. Without `kind`: the same,
    with the account's grid for the place instead of one cell's decisions."""
    caller = account_caller(request, access)
    place = _place(access, engagement, space)
    principal = _about(access, caller, subject, place)
    facts = access.facts_of(principal)
    decisions = [] if kind is None else [
        decided_cell(principal, facts, Cell(place.engagement or "", place.space, kind), asked,
                     authorizer=access.authorizer, engagement=access.engagement)
        for asked in MASK_ACTIONS if action in (None, asked)
    ]
    return {
        "subject": _named(access, principal.id), "engagement": place.engagement, "space": place.space, "kind": kind,
        "decisions": [
            {"action": decided.action, "permitted": decided.permitted, "reason": decided.reason,
             "policies": list(decided.policies), "grants": [grant_as_shown(grant) for grant in decided.grants]}
            for decided in decisions
        ],
        "cells": _grid(access.mask_of(principal), access.grid(), place) if kind is None else [],
        "grants": [grant_as_shown(grant) for grant in grants_about(facts, place)],
        "administered_by": _administrators(access, place),
    }
