"""The deployment's policy set: reading what is in force, and activating another. For system administrators."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from src.application.access.activation import MaskChange, PolicySetInvalid
from src.application.access.activation_history import ActivationEntry
from src.application.access.decision_log import RecordedDecision
from src.application.access.scope_mask import cell_key
from src.application.response_shaping import page_body
from src.domain.clock import epoch_seconds
from src.domain.paging import SortKey, page_in_order
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import (
    PolicyActivationPageResponse,
    PolicyActivationTextResponse,
    PolicyPreviewResponse,
    PolicySetResponse,
)
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    FieldError,
    ValidationErrorDetails,
)
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY, error_response
from src.infrastructure.rest.routers._paging import PageQuery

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


def _newest_first(row: dict[str, Any]) -> SortKey:
    """A row's place where the latest activation comes first: a key that grows as the id falls."""
    return (f"{10**12 - int(row['id']):013d}",)


def _activation(entry: ActivationEntry, newest: int) -> dict[str, Any]:
    return {
        "id": str(entry.sequence), "at": entry.at, "by": entry.by,
        "policy_digest": entry.policy_digest, "engine_version": entry.engine_version,
        "held_back": entry.held_back, "in_force": entry.sequence == newest,
    }


@router.get("/admin/api/access/policy-set/activations", response_model=PolicyActivationPageResponse,
            summary="Every time a policy set was put in force, newest first")
def list_policy_activations(
    request: Request, page: PageQuery, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Who changed what the deployment permits, and when. Nothing is removed from it. The policy text of
    one activation is read by its id."""
    account_caller(request, access)
    history = access.authorizer.history()
    newest = history[-1].sequence if history else 0
    rows = [_activation(entry, newest) for entry in history]
    return page_body(page_in_order(rows, key=_newest_first, request=page))


@router.get("/admin/api/access/policy-set/activations/{activation_id}", response_model=PolicyActivationTextResponse,
            responses={404: error_response("No such activation")},
            summary="One activation, with the policy text it put in force")
def read_policy_activation(
    activation_id: str, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    account_caller(request, access)
    history = access.authorizer.history()
    found = [entry for entry in history if str(entry.sequence) == activation_id]
    policies = access.authorizer.policies_at(found[0].sequence) if found else None
    if policies is None:
        raise ApiError(404, "not_found", "There is no such activation.")
    return {**_activation(found[0], history[-1].sequence), "policies": policies}
