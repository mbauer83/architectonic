"""The deployment's policy set: reading what is in force, and activating another. For system owners."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from src.application.access.activation import PolicySetInvalid, cell_key
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import PolicySetResponse
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    FieldError,
    NotConfiguredDetails,
    ValidationErrorDetails,
)
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.routers._openapi import TAG_ACCESS, error_response

router = APIRouter(tags=[TAG_ACCESS])


class NewPolicySet(BaseModel):
    #: Cedar policy text; empty for the shipped policies alone.
    policies: str = Field(max_length=200_000)


def _actor(request: Request, access: AccessRuntime) -> str:
    principal = principal_of(request)
    if access.identity is None or principal is None:
        raise ApiError(
            409, "not_configured", "This backend runs without accounts.",
            NotConfiguredDetails(capability="accounts", remedy="Set auth.mode: required to serve accounts."),
        )
    return principal.id


def _read(access: AccessRuntime) -> dict[str, Any]:
    active = access.authorizer
    record = active.record
    return {
        "policies": active.policies,
        "activated_at": record.at if record else None,
        "activated_by": record.by if record else None,
        "activation_id": active.activation_id,
        "engine_version": active.activation.engine_version,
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
    _actor(request, access)
    return _read(access)


@router.put("/admin/api/access/policy-set", response_model=PolicySetResponse,
            responses={422: error_response("The policy set is refused; each reason names what is at fault")},
            summary="Verify a policy set and put it in force")
def replace_policy_set(
    body: NewPolicySet, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The set is checked before it replaces the one in force, and refused as a whole: where it does not
    parse or validate, where it would deny a system owner an administration operation, and where a policy
    fails to evaluate. A refused set changes nothing. Activating also releases what was held back."""
    actor = _actor(request, access)
    try:
        access.activate(body.policies, by=actor)
    except PolicySetInvalid as invalid:
        raise ApiError(
            422, "validation_error", "The policy set was not activated.",
            ValidationErrorDetails(
                field_errors=[FieldError(field="policies", message=problem) for problem in invalid.problems]
            ),
        ) from invalid
    return _read(access)
