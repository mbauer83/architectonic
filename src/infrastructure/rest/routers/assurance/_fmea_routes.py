"""Failure-mode analysis REST surface.

Its own router rather than an addition to the signals routes: the two share no state, and the
signals module is already close to the length policy. Every route here is unlock-gated and
exposure-filtered like the rest of the assurance surface — a locked store answers 423 and never a
partial result.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from src.application.assurance.exposure import AssuranceExposurePolicy, exposure_policy_of
from src.application.assurance.fmea_factors import (
    FactorInvalid,
    FactorLegacyInvalid,
    FactorNodeNotFound,
    FactorRecorded,
    FactorStoreLocked,
    RecordFactorRequest,
    record_factor_assessment,
)
from src.application.assurance.fmea_failure_mode_read import NotAFailureMode, failure_mode_factors
from src.application.assurance.fmea_matrix import (
    FMEA_METHOD,
    MatrixAnalysisNotFound,
    MatrixMethodMismatch,
    MatrixPageRequest,
    matrix_of_analysis,
)
from src.application.assurance.fmea_occurrence_evidence import FACTS_PER_PAGE
from src.application.assurance.legacy_invalid import LegacyInvalidNode
from src.config.git_identity import recording_identity
from src.domain.assurance.fmea_factors import OCCURRENCE_SCALE
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, PageRequest
from src.infrastructure.assurance.architecture_basis import current_architecture_basis
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.rest.contracts.assurance_fmea import (
    FmeaFactorRecordedResponse,
    FmeaFailureModeFactorsResponse,
    FmeaMatrixResponse,
)
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    FieldError,
    LegacyInvalidDetails,
    MethodMismatchDetails,
    NotAFailureModeDetails,
    ValidationErrorDetails,
)
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_FMEA
from src.infrastructure.rest.routers.assurance._http import locked_response as _locked_response
from src.infrastructure.rest.routers.assurance._http import not_found_response as _not_found_response
from src.infrastructure.rest.routers.assurance._http import ok as _ok

fmea_router = APIRouter(tags=[TAG_ASSURANCE_FMEA])

_NO_STORE = "no-store"


def _policy() -> tuple[object, AssuranceExposurePolicy]:
    # Defined locally (not imported) so the context lookup is patched at this module.
    ctx = get_assurance_context()
    return ctx, exposure_policy_of(ctx)


@fmea_router.get("/api/assurance/analyses/{analysis_id}/matrix",
    response_model=FmeaMatrixResponse)
def fmea_matrix(
    analysis_id: str,
    limit: Annotated[int | None, Query(
        description=f"Rows per page; default {DEFAULT_LIMIT}, at most {MAX_LIMIT}.",
    )] = None,
    cursor: Annotated[str | None, Query(
        description="The `next_cursor` of the previous page; omitted for the first.",
    )] = None,
) -> JSONResponse:
    """One page of the failure-mode matrix of one analysis: candidate elements crossed with the guidewords.

    Paged by row, in element-id order, because the grid grows with the analysis: unpaged, with the
    drafted occurrence rationale copied onto every recorded cell, fifty rows were over a megabyte.
    The rationale is now stated once per (element, concern class) in ``evidence``.

    The analysis is required, and it is the path. Unscoped, this returned every failure mode in the
    store under a heading that said "all" — a matrix is a projection *of an analysis*, and there is
    no analysis-free reading of a priority ranking. An analysis of another method has no matrix, so
    that is a typed 409 rather than an empty grid that reads like a clean sheet.

    Exposure-filtered before anything is assembled, so a withheld node cannot influence a count or
    a priority a caller can see. Rows are scoped to the candidate set; the causal chain behind them
    is read in full, because a failure mode's hazards belong to the analysis that produced them and
    filtering the traversal would report every matrix as incomplete.
    """
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    outcome = matrix_of_analysis(
        analysis_id,
        store=ctx.store,  # type: ignore[attr-defined]
        policy=pol,
        read_basis=current_architecture_basis,
        page=MatrixPageRequest(limit=limit, cursor=cursor),
    )
    if isinstance(outcome, MatrixAnalysisNotFound):
        raise _not_found_response()
    if isinstance(outcome, MatrixMethodMismatch):
        raise ApiError(
            409,
            "analysis_method_mismatch",
            "a failure-mode matrix is a projection of an FMEA analysis",
            MethodMismatchDetails(
                analysis_id=analysis_id,
                expected_method=FMEA_METHOD,
                actual_method=outcome.actual_method,
            ),
        )
    # The occurrence vocabulary travels with the matrix. A recording surface has to offer the
    # members of the scale and nothing else, and restating them in the client would be a second
    # source of truth for an ordinal set whose order is load-bearing.
    return _ok({
        "analysis_id": analysis_id,
        "rows": list(outcome.rows),
        "total": outcome.total,
        "next_cursor": outcome.next_cursor,
        "next_actions": outcome.next_actions,
        "evidence": dict(outcome.evidence),
        "occurrence_scale": list(OCCURRENCE_SCALE),
    }, FmeaMatrixResponse)


@fmea_router.get("/api/assurance/nodes/{node_id}/factors",
    response_model=FmeaFailureModeFactorsResponse)
def fmea_failure_mode_factors(
    node_id: str,
    limit: Annotated[int | None, Query(
        description=f"Facts of the occurrence evidence per page; default {FACTS_PER_PAGE}, at most {MAX_LIMIT}.",
    )] = None,
    cursor: Annotated[str | None, Query(
        description="The evidence's `next_cursor` from the previous page; omitted for the first.",
    )] = None,
) -> JSONResponse:
    """One failure mode's factors, and the basis digest each judgement must be recorded against.

    Read directly rather than found in a matrix cell, so it answers for every failure mode — one bound
    to no element, one whose element no control structure names, one with no guideword, and one
    sharing its cell — and ``placement`` says which. Found through a cell, all four answered nothing,
    and a judgement about them could not be recorded because its digest could not be read.

    The occurrence evidence is stated one page of facts at a time, as the MCP read states it:
    ``limit`` and ``cursor`` page it, and the factors and digests are the same on every page.

    The address is the node, beside ``factor-assessments``: this reads the effective values that
    series produces. Anything that is not a visible failure mode is the same 404 the write answers.
    """
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    outcome = failure_mode_factors(
        node_id,
        store=ctx.store,  # type: ignore[attr-defined]
        policy=pol,
        read_basis=current_architecture_basis,
    )
    if isinstance(outcome, NotAFailureMode):
        raise _not_a_failure_mode(outcome.node_id)
    return _ok(outcome.report(PageRequest(limit=limit, cursor=cursor)), FmeaFailureModeFactorsResponse)


def _not_a_failure_mode(node_id: str) -> ApiError:
    return ApiError(
        404,
        "not_a_failure_mode",
        "No failure mode with this id — a factor rates a failure mode.",
        NotAFailureModeDetails(node_id=node_id),
    )


class SetFactorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor: str
    value: str
    justification: str
    #: The derivation's digest, for severity and detectability.
    basis_digest: str = ""
    #: For occurrence: each evidence row the judgement rests on, by kind, with the digest it was read with.
    cited_facts: dict[str, str] | None = None


@fmea_router.post("/api/assurance/nodes/{node_id}/factor-assessments", status_code=200,
    response_model=FmeaFactorRecordedResponse)
def set_fmea_factor(node_id: str, body: SetFactorBody) -> JSONResponse:
    """Append one factor judgement to a failure mode's assessment series.

    POST, not PUT: this *appends a revision* rather than replacing a value, so PUT would have
    promised an idempotence the surface does not have — sending the same judgement twice produces
    two revisions, and that is the point of keeping the series. The node is the path; its own
    provenance decides which analysis owns the judgement, so no body names one.
    """
    ctx = get_assurance_context()
    result = run_write(lambda: record_factor_assessment(
        RecordFactorRequest(
            node_id=node_id,
            factor=body.factor,
            value=body.value,
            justification=body.justification,
            author=recording_identity(),
            basis_digest=body.basis_digest,
            cited_facts=body.cited_facts,
        ),
        store=ctx.store,
        archive=ctx.archive,
    ))
    if isinstance(result, FactorStoreLocked):
        raise _locked_response()
    if isinstance(result, FactorLegacyInvalid):
        raise ApiError(
            409,
            "node_legacy_invalid",
            LegacyInvalidNode(node_id=result.node_id).message,
            LegacyInvalidDetails(
                node_id=result.node_id, permitted_operation=result.permitted_operation
            ),
        )
    if isinstance(result, FactorNodeNotFound):
        raise _not_a_failure_mode(result.node_id)
    if isinstance(result, FactorInvalid):
        # `validation_error`: these are field rejections, and `FieldError` is where every surface on
        # this API carries them. A code of its own would have made a client branch on the *route* to
        # find out how to read a field error.
        raise ApiError(
            422,
            "validation_error",
            "The factor assessment was rejected.",
            ValidationErrorDetails(
                field_errors=[FieldError(field=e.field, message=e.message) for e in result.errors]
            ),
        )
    assert isinstance(result, FactorRecorded)
    return _ok({
        "node_id": result.node_id,
        "factor": result.factor,
        "value": result.value,
        "revision": result.revision,
        "created_at": result.created_at,
    }, FmeaFactorRecordedResponse)
