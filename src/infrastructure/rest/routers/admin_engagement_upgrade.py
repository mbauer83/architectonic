"""Reviewing, accepting and rejecting the upgrade of an engagement attached read-only. [EN.2, Q11]

The review is a read: the steps run on a copy and each file they would change is shown, with a digest.
The decision, held to that digest, accepts or rejects. Accepting commits what the steps wrote as the
deployment's machine account and publishes it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from src.application.access.acting import acting_as
from src.application.engagements.attach import AttachRefused
from src.application.engagements.upgrade import (
    UpgradeReview,
    accept_upgrade,
    attached_read_only,
    reject_upgrade,
)
from src.application.server_locations import without_locations
from src.domain.clock import epoch_seconds
from src.infrastructure.backend.engagement_attachments import ProcessServing, attachment_root
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.engagements import UpgradeDecisionResponse, UpgradeReviewResponse
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._openapi import error_response
from src.infrastructure.workspace.engagement_sources import FOLDER
from src.infrastructure.workspace.engagement_upgrade import GitUpgradePublisher, RepositoryUpgrade

router = APIRouter(tags=["admin"])


class UpgradeDecision(Stated):
    decision: Literal["accept", "reject"]
    #: The digest of the review that was shown; required to accept.
    expected_digest: str | None = Field(default=None, max_length=64)


def _review_shown(review: UpgradeReview) -> dict[str, Any]:
    return {
        "name": review.name, "from_format": review.from_format, "to_format": review.to_format,
        "steps": [
            {"step_id": step.step_id, "description": step.description,
             "files": [{"path": change.path, "diff": change.diff} for change in step.files]}
            for step in review.steps
        ],
        "digest": review.digest,
    }


def _served_root(access: AccessRuntime, name: str) -> Path:
    """The repository of a served engagement, or of one attached and waiting for its upgrade."""
    served = _served.find(name)
    root = served.root if served is not None else attachment_root(access, name)
    if root is None:
        raise ApiError(404, "not_found", "No engagement of that name is served.")
    try:
        attached_read_only(access.accounts, name)
    except AttachRefused as refused:
        raise ApiError(409, "conflict", str(refused)) from refused
    return root


_ADDRESS = "/admin/api/engagements/{name}/upgrade"
_NOT_SERVED = error_response("No engagement of that name is served")
_NOT_DUE = error_response("It was not attached for an upgrade, or the upgrade changed since its review")


@router.get(_ADDRESS, response_model=UpgradeReviewResponse, summary="Review the upgrade of an engagement",
            responses={404: _NOT_SERVED, 409: _NOT_DUE})
def review_an_upgrade(name: str, request: Request, access: AccessRuntime = Depends(access_dependency)) -> Any:
    """What upgrading the repository of an engagement attached read-only would change, step by step and
    file by file, worked out on a copy of it. Nothing is written."""
    account_caller(request, access)
    root = _served_root(access, name)
    try:
        return _review_shown(RepositoryUpgrade().review(name, root))
    except RuntimeError as failed:
        raise ApiError(409, "conflict", without_locations(str(failed), {root: FOLDER})) from failed


@router.post(
    _ADDRESS, response_model=UpgradeDecisionResponse, summary="Accept or reject the upgrade of an engagement",
    responses={404: _NOT_SERVED, 409: _NOT_DUE, 422: error_response("An accept names no review")},
)
def decide_an_upgrade(
    name: str, body: UpgradeDecision, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> Any:
    """`accept` applies the steps as one commit (`Requested-by:` the administrator, `Upgraded-from:
    format N`) and pushes it, or — where the remote refuses — pushes it to `arch-upgrade/format-<N>` and
    keeps the engagement read-only until that is merged and pulled. `reject` keeps it attached read-only."""
    caller = account_caller(request, access)
    root = _served_root(access, name)
    if body.decision == "reject":
        reject_upgrade(access.accounts, name, by=caller.id, now=epoch_seconds())
        return {"decision": "reject", "published": None, "branch": None, "read_only": True}
    if body.expected_digest is None:
        message = "An upgrade is accepted as it was reviewed: give the review's digest."
        details = ValidationErrorDetails(field_errors=[FieldError(field="expected_digest", message=message)])
        raise ApiError(422, "validation_error", message, details)
    attribution = access.attribution_of(caller)
    try:
        # The machine account commits and authors the upgrade; the administrator is its `Requested-by:`.
        with acting_as(caller, None):
            accepted = accept_upgrade(
                access.accounts, name, root, expected_digest=body.expected_digest, runner=RepositoryUpgrade(),
                publisher=GitUpgradePublisher(), serving=ProcessServing(),
                requested_by=attribution.requested_by if attribution else str(caller.id), by=caller.id,
                now=epoch_seconds(),
            )
    except AttachRefused as refused:
        raise ApiError(409, "conflict", str(refused)) from refused
    except RuntimeError as failed:  # applying, committing or pushing failed: said without where the repository is
        raise ApiError(409, "conflict", without_locations(str(failed), {root: FOLDER})) from failed
    return {
        "decision": "accept", "published": accepted.published, "branch": accepted.branch,
        "read_only": accepted.read_only,
    }
