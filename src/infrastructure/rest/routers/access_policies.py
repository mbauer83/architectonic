"""The deployment's policy set: reading what is in force, and activating another. For system administrators."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from src.application.access.activation import MaskChange, PolicySetInvalid
from src.application.access.decision_log import RecordedDecision
from src.application.access.scope_mask import cell_key
from src.domain.clock import epoch_seconds
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import PolicyPreviewResponse, PolicySetResponse
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    FieldError,
    ValidationErrorDetails,
)
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY, error_response

router = APIRouter(tags=[TAG_ACCESS_POLICY])


class NewPolicySet(BaseModel):
    #: Cedar policy text; empty for the shipped policies alone.
    policies: str = Field(max_length=200_000)
    #: The digest of the preview the system administrator was shown. Given, the set is activated only if activating it
    #: now would change exactly that.
    expected_digest: str | None = Field(default=None, max_length=64)


class PolicySetText(BaseModel):
    policies: str = Field(max_length=200_000)


_SHOWN = 500


def _changes(changes: tuple[MaskChange, ...]) -> list[dict[str, Any]]:
    return [
        {
            "subject": change.subject, "repository": change.cell.repository, "space": change.cell.space,
            "kind": change.cell.kind, "type": change.cell.artifact_type, "action": change.action,
        }
        for change in changes[:_SHOWN]
    ]


def _read(access: AccessRuntime) -> dict[str, Any]:
    active = access.authorizer
    record = active.record
    return {
        "policies": active.policies,
        "activated_at": record.at if record else None,
        "activated_by": record.by if record else None,
        "activation_id": active.activation_id,
        "engine_version": active.activation.engine_version,
        "roles": list(active.roles),
        "awaiting_reactivation": [
            {
                "repository": cell.repository, "space": cell.space, "kind": cell.kind, "type": cell.artifact_type,
                "action": action,
            }
            for cell, action in sorted(active.awaiting, key=lambda pair: (*cell_key(pair[0]), pair[1]))
        ],
    }


@router.get("/admin/api/access/policy-set", response_model=PolicySetResponse,
            summary="The deployment's own policies in force, and what is held back")
def read_policy_set(request: Request, access: AccessRuntime = Depends(access_dependency)) -> dict[str, Any]:
    account_caller(request, access)
    return _read(access)


@router.post("/admin/api/access/policy-set/preview", response_model=PolicyPreviewResponse,
             summary="What activating a policy set would change")
def preview_policy_set(
    body: PolicySetText, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Who would gain and who would lose what, against what is in force now, and every reason the set
    could not be activated. Changes nothing."""
    account_caller(request, access)
    preview = access.preview(body.policies)
    return {
        "problems": list(preview.problems), "gained": _changes(preview.gained), "lost": _changes(preview.lost),
        "gained_total": len(preview.gained), "lost_total": len(preview.lost), "digest": preview.digest,
    }


@router.put("/admin/api/access/policy-set", response_model=PolicySetResponse,
            responses={422: error_response("The policy set is refused; each reason names what is at fault")},
            summary="Verify a policy set and put it in force")
def replace_policy_set(
    body: NewPolicySet, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The set is checked before it replaces the one in force, and refused as a whole: where it does not
    parse or validate, where it would deny a system administrator an administration operation, and where a policy
    fails to evaluate. A refused set changes nothing. Activating also releases what was held back."""
    caller = account_caller(request, access)
    actor = caller.id
    preview = access.preview(body.policies)
    if body.expected_digest is not None and body.expected_digest != preview.digest:
        raise ApiError(
            409, "conflict",
            "Activating this set would no longer change what you were shown. Look at the preview again.",
        )
    try:
        access.activate(body.policies, by=actor)
    except PolicySetInvalid as invalid:
        raise ApiError(
            422, "validation_error", "The policy set was not activated.",
            ValidationErrorDetails(
                field_errors=[FieldError(field="policies", message=problem) for problem in invalid.problems]
            ),
        ) from invalid
    if access.decision_log is not None:
        # Beside the decision that allowed the request: what the activation changed, by its digest.
        access.decision_log.record(RecordedDecision(
            at=epoch_seconds(), principal_id=actor, token_id=None, operation_id="access_replace_policy_set",
            action="administer", resource='Deployment::"deployment"', outcome="allow", reason=None,
            determining=(f"mask-diff:{preview.digest}", f"gained:{len(preview.gained)}", f"lost:{len(preview.lost)}"),
        ))
    return _read(access)
