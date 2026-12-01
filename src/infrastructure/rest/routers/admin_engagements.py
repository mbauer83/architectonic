"""The engagements a deployment serves, administered by its system administrators. [G19]

`POST` with `check=true` looks at a repository offered as an engagement and answers what it found and a
digest; `POST` without it attaches the repository, held to that digest. `DELETE` detaches one that was
attached here — with `preview=true` it answers what would end, and otherwise it needs the name typed.
"""

from __future__ import annotations

import threading
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import Field

from src.application.access.grants import current_grants
from src.application.engagements.attach import AttachRefused, attach_engagement, detach_engagement
from src.application.engagements.check import check_engagement
from src.application.repository_upgrade.registry import FORMAT_CONTRACT_VERSION
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import GrantScope
from src.domain.paging import page_in_order
from src.domain.repository.engagement_inspection import (
    EngagementSource,
    Inspection,
    SourceRefused,
    folder_source,
    git_source,
)
from src.infrastructure.backend.engagement_attachments import (
    ProcessServing,
    attaching,
    attachment_root,
    engagements_directory,
)
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.repository_upgrade.config_store import read_format_contract_version
from src.infrastructure.rest.contracts.engagements import (
    EngagementCheckResponse,
    EngagementDetachPreviewResponse,
    EngagementPageResponse,
    EngagementResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._access_authority import administrators_of
from src.infrastructure.rest.routers._grant_rows import grant_as_shown
from src.infrastructure.rest.routers._openapi import error_response
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.workspace.engagement_sources import FetchFailed

router = APIRouter(tags=["admin"])

_ENGAGEMENTS = "/admin/api/engagements"
#: One attach or detach at a time: each changes what this process serves.
_changing = threading.Lock()


class GitSourceBody(Stated):
    kind: Literal["git"]
    #: https:// or ssh://; cloned with the deployment's machine account.
    url: str = Field(min_length=1, max_length=2048)
    branch: str = Field(default="main", min_length=1, max_length=255)


class FolderSourceBody(Stated):
    kind: Literal["folder"]
    #: Relative to the engagements directory, and inside it.
    path: str = Field(min_length=1, max_length=1024)


class EngagementOffer(Stated):
    #: What the engagement is called, and its address: `/e/<name>/`.
    name: str = Field(min_length=1, max_length=64)
    source: GitSourceBody | FolderSourceBody = Field(discriminator="kind")
    #: The digest of the check the administrator was shown; required to attach.
    expected_digest: str | None = Field(default=None, max_length=64)


def _invalid(field: str, message: str) -> ApiError:
    details = ValidationErrorDetails(field_errors=[FieldError(field=field, message=message)])
    return ApiError(422, "validation_error", message, details)


def _source(body: EngagementOffer) -> EngagementSource:
    stated = body.source
    return git_source(stated.url, stated.branch) if isinstance(stated, GitSourceBody) else folder_source(stated.path)


def _check_shown(found: Inspection, source: EngagementSource) -> dict[str, Any]:
    reading = found.format
    return {
        "name": found.name, "source": source.shown, "outcome": found.outcome, "read_only": found.read_only,
        "format": {
            "standing": reading.standing, "recorded": reading.recorded, "product": FORMAT_CONTRACT_VERSION,
            "upgrade_steps": list(reading.upgrade_steps), "reason": reading.reason,
        },
        "findings": [
            {"kind": finding.kind, "path": finding.path, "detail": finding.detail, "refuses": finding.refuses}
            for finding in found.findings
        ],
        "digest": found.digest,
    }


def _spaces_holding(access: AccessRuntime, name: str) -> list[str]:
    with access.accounts.store.reading() as view:
        return sorted({space for space, member in view.space_content() if member.engagement == name})


def _engagement(access: AccessRuntime, name: str) -> dict[str, Any]:
    """An engagement served, or attached and waiting for its upgrade, as the list shows it."""
    with access.accounts.store.reading() as view:
        attached = next((held for held in view.attached_engagements() if held.name == name), None)
        waiting = view.upgrades_awaiting_merge().get(name)
    served = _served.find(name)
    root = served.root if served is not None else attachment_root(access, name)
    return {
        "name": name, "address": f"/e/{name}/", "origin": "attached" if attached else "start",
        "source": attached.source if attached else None,
        "read_only": served.read_only if served is not None else True, "pending_upgrade": served is None,
        "awaiting_merge": {"branch": waiting[0], "commit": waiting[1], "since": waiting[2]} if waiting else None,
        "format_contract": read_format_contract_version(root) if root is not None else None,
        "spaces": _spaces_holding(access, name),
        "administrators": administrators_of(access.at(name, None), GrantScope(name)),
        "attached_at": attached.attached_at if attached else None,
        "attached_by": attached.attached_by if attached else None,
    }


def _known(access: AccessRuntime) -> list[str]:
    """Every engagement served, and every one attached that waits for its upgrade."""
    with access.accounts.store.reading() as view:
        attached = [held.name for held in view.attached_engagements()]
    return list(dict.fromkeys([*(served.name for served in _served.served()), *attached]))


def _refusal(refused: SourceRefused | FetchFailed | AttachRefused) -> ApiError:
    match refused:
        case SourceRefused():
            return _invalid(refused.about, str(refused))
        case FetchFailed():
            return ApiError(409, "conflict", f"The repository could not be fetched: {refused}")
        case AttachRefused():
            return ApiError(409, "conflict", str(refused))


@router.get(_ENGAGEMENTS, response_model=EngagementPageResponse, summary="The engagements this deployment serves")
def list_engagements(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Each engagement served, by name: its address, whether it was attached here and from what, whether
    it is read-only, its format, the spaces that hold it and who administers it."""
    account_caller(request, access)
    rows = [_engagement(access, name) for name in _known(access)]
    return page_body(page_in_order(rows, key=lambda row: row["name"], request=page))


@router.post(
    _ENGAGEMENTS, response_model=EngagementResponse, status_code=201, summary="Check or attach an engagement",
    responses={
        200: {"model": EngagementCheckResponse, "description": "The check; nothing was attached or kept"},
        409: error_response("The repository could not be fetched, changed since its check, or was refused"),
        422: error_response("The name or the source is not acceptable, or the add names no check"),
    },
)
def add_engagement(
    body: EngagementOffer, request: Request,
    check: bool = Query(default=False, description="Look at the repository and answer what was found; attach nothing"),
    access: AccessRuntime = Depends(access_dependency),
) -> Any:
    """Check a repository offered as an engagement, or attach it. The add fetches or looks at it again and
    attaches it only where it is still what was checked (`expected_digest`). An upgradable repository is
    attached read-only; a refused one is not attached."""
    caller = account_caller(request, access)
    directory = engagements_directory()
    if directory is None:
        raise ApiError(409, "conflict", "This backend runs in no workspace, so it has no engagements directory.")
    if not check and body.expected_digest is None:
        raise _invalid("expected_digest", "An engagement is attached as it was checked: give the check's digest.")
    with _changing:
        how = attaching(directory, access)
        try:
            source = _source(body)
            if check:
                found = check_engagement(
                    body.name, source, directory=how.directory, taken=how.taken, served_roots=how.served_roots,
                    fetcher=how.fetcher, inspect=how.inspect,
                )
                return JSONResponse(_check_shown(found, source))
            attach_engagement(
                access.accounts, body.name, source, expected_digest=body.expected_digest or "", attaching=how,
                by=caller.id, now=epoch_seconds(),
            )
        except (SourceRefused, FetchFailed, AttachRefused) as refused:
            raise _refusal(refused) from refused
    return _engagement(access, body.name)


def _what_ends(access: AccessRuntime, name: str) -> dict[str, Any]:
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        roles = [grant_as_shown(grant) for grant in current_grants(view, now) if grant.scope.engagement == name]
        groups = sorted(group.name for group in view.groups() if group.engagement == name)
        tokens = sum(1 for token in view.tokens() if token.usable_at(now) and token.scope.engagements == {name})
    return {"name": name, "roles": roles, "groups": groups, "tokens": tokens, "spaces": _spaces_holding(access, name)}


@router.delete(
    f"{_ENGAGEMENTS}/{{name}}", status_code=204, summary="Detach an engagement",
    responses={
        200: {"model": EngagementDetachPreviewResponse, "description": "What detaching would end; nothing changed"},
        404: error_response("No engagement of that name is served"),
        409: error_response("The engagement was not attached here: its start configuration serves it"),
        422: error_response("The name was not typed to confirm"),
    },
)
def detach_an_engagement(
    name: str, request: Request,
    preview: bool = Query(default=False, description="Answer what detaching would end, and change nothing"),
    confirm: str | None = Query(default=None, max_length=64, description="The engagement's name, typed"),
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """Stop serving an engagement attached here. Its repository stays where it is, and so do the roles,
    groups and tokens that name it: they grant nothing while it is not served."""
    caller = account_caller(request, access)
    if name not in _known(access):
        raise ApiError(404, "not_found", "No engagement of that name is served.")
    with access.accounts.store.reading() as view:
        if not any(held.name == name for held in view.attached_engagements()):
            raise _refusal(AttachRefused(
                "not_attached", f"{name} is served by the backend's start configuration; it is not detached here.",
            ))
    if preview:
        return JSONResponse(_what_ends(access, name))
    if confirm != name:
        raise _invalid("confirm", "Type the engagement's name to detach it.")
    with _changing:
        try:
            detach_engagement(access.accounts, name, serving=ProcessServing(), by=caller.id, now=epoch_seconds())
        except AttachRefused as refused:
            raise _refusal(refused) from refused
    return Response(status_code=204)
