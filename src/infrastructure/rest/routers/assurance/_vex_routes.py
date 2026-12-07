"""Read and record revisions of a finding's VEX assessment."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status

from src.application.response_shaping import records_page
from src.application.security_signals.vex import (
    RecordVexRequest,
    VexInvalid,
    VexNothingAssessed,
    list_vex_revisions,
    record_vex_assessment,
)
from src.config.git_identity import recording_identity
from src.infrastructure.assurance.anchor_reader import signal_anchor
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.rest.contracts.assurance_signals import VexAssessmentListResponse, VexAssessmentResponse
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.assurance._http import not_found as _not_found
from src.infrastructure.rest.routers.assurance._http import store_locked as _store_locked
from src.infrastructure.rest.routers.assurance._signal_access import mutating_context, readable_context

vex_router = APIRouter()


class RecordVexBody(Stated):
    canonical_component_id: str
    canonical_vulnerability_id: str
    vex_status: str
    justification: str = ""
    source: str = ""


@vex_router.post("/api/assurance/arch-artifacts/{arch_artifact_id}/vex-assessments",
    summary="Record a VEX assessment", response_model=VexAssessmentResponse)
def record_vex(arch_artifact_id: str, body: RecordVexBody) -> dict[str, Any]:
    ctx = mutating_context()
    vex_store, snapshot_store = ctx.vex_store, ctx.snapshot_store
    if vex_store is None or snapshot_store is None:  # unreachable when the capability allowed the write
        raise _store_locked()
    result = run_write(lambda: record_vex_assessment(
        RecordVexRequest(
            anchor_entity_id=signal_anchor(arch_artifact_id),
            canonical_component_id=body.canonical_component_id,
            canonical_vulnerability_id=body.canonical_vulnerability_id,
            vex_status=body.vex_status,
            justification=body.justification,
            author=recording_identity(),
            source=body.source,
        ),
        store=vex_store, findings=snapshot_store,
    ))
    if isinstance(result, VexNothingAssessed):
        raise _not_found(result.message)
    if isinstance(result, VexInvalid):
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "invalid_vex_assessment",
            "the assessment was rejected",
            ValidationErrorDetails(
                field_errors=[FieldError(field=e.field, message=e.message) for e in result.errors]
            ),
        )
    return {
        "assessment_id": result.assessment_id,
        "revision": result.revision,
        "created_at": result.created_at,
    }


@vex_router.get("/api/assurance/arch-artifacts/{arch_artifact_id}/vex-assessments",
    summary="VEX revisions for one component/vulnerability pair",
    response_model=VexAssessmentListResponse,
    response_model_exclude_unset=True)
def list_vex(
    arch_artifact_id: str,
    canonical_component_id: str,
    canonical_vulnerability_id: str,
    page: PageQuery,
) -> dict[str, Any]:
    ctx, pol = readable_context()
    vex_store, snapshot_store = ctx.vex_store, ctx.snapshot_store
    if vex_store is None or snapshot_store is None:
        return {**records_page([], page, by=_VEX_ORDER), "visibility_limited": pol.scope().visibility_limited}
    visible = list_vex_revisions(
        signal_anchor(arch_artifact_id), canonical_component_id, canonical_vulnerability_id,
        store=vex_store, findings=snapshot_store, policy=pol,
    )
    if isinstance(visible, VexNothingAssessed):
        raise _not_found(visible.message)
    return {**records_page(visible, page, by=_VEX_ORDER), "visibility_limited": pol.scope().visibility_limited}


#: A pair's revisions in the order they were recorded.
_VEX_ORDER = ("revision", "assessment_id")
