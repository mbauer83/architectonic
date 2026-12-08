"""The failure-mode factor write tool.

Registered separately from the general assurance write tools because it does not go through the
node/edge mutation protocol: a factor judgement is an append to a revision series, and routing it
through whole-object node editing would destroy exactly the provenance it exists to keep.

VEX assessments follow the same shape: one revision per judgement, recorded by
`assurance_record_vex_assessment` (`security_write_tools`).
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.fmea_factors import (
    FactorInvalid,
    FactorNodeNotFound,
    FactorRecorded,
    FactorStoreLocked,
    RecordFactorRequest,
    record_factor_assessment,
)
from src.config.git_identity import recording_identity
from src.domain.assurance.fmea_factors import FACTOR_SCALES, FMEA_FACTORS
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp import _refusals
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.mcp.refusal_details import FieldRejection
from src.infrastructure.mcp.tool_annotations import LOCAL_WRITE


def _scale_help() -> str:
    return "; ".join(f"{factor}: {' < '.join(FACTOR_SCALES[factor])}" for factor in FMEA_FACTORS)


def register_fmea_write_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_set_fmea_factor",
        description=(
            "Record a human judgement of one failure-mode factor, as a new immutable revision. "
            "Severity and detectability are normally DERIVED from the model — assert them only to "
            "correct a derivation, with a rationale saying why. Occurrence is asserted-only: "
            "nothing in the model measures a failure rate, so there is no derived value to correct. "
            "Every assertion needs a rationale; a factor sets a priority band, so an unexplained "
            "value cannot be defended in review. The server records who made the judgement. "
            f"Scales, weakest to strongest — {_scale_help()}. "
            "For severity and detectability, `basis_digest` names the picture of the model the judgement was "
            "made against (obtain it from the failure mode's current factor report); when the model moves, the "
            "judgement stops applying and the derived value stands again, with this revision retained. "
            "For occurrence, pass `cited_facts` instead: the evidence rows the judgement rests on, each row's "
            "kind mapped to the digest it was read with (the rows of the factor report's occurrence_evidence). "
            "The judgement stops applying when a cited row's statement changes, and only then. {} rests on "
            "none of the model's facts — operating experience — and is legitimate. Write the justification "
            "yourself; never paste the facts. "
            "There is no risk priority number: multiplying ordinals is not a quantity."
        ),
        annotations=LOCAL_WRITE,
    )
    def assurance_set_fmea_factor(
        node_id: str,
        factor: str,
        value: str,
        justification: str,
        basis_digest: str = "",
        cited_facts: dict[str, str] | None = None,
    ) -> dict[str, object]:
        result = run_write(lambda: record_factor_assessment(
            RecordFactorRequest(
                node_id=node_id,
                factor=factor,
                value=value,
                justification=justification,
                author=recording_identity(),
                basis_digest=basis_digest,
                cited_facts=cited_facts,
            ),
            store=ctx.store,
            archive=ctx.archive,
        ))
        return _envelope(result, ctx, named_by={"node_id": node_id})


def _envelope(result: Any, ctx: Any) -> dict[str, object]:
    if isinstance(result, FactorStoreLocked):
        return ctx.locked_response()
    if isinstance(result, FactorNodeNotFound):
        return _refusals.not_a_failure_mode(result.node_id)
    if isinstance(result, FactorInvalid):
        # `invalid_factor_assessment` was a word only this surface knew. These are field
        # rejections, which the shared vocabulary already names.
        return _refusals.rejected_fields(
            [FieldRejection(field=e.field, message=e.message) for e in result.errors],
            path="factor",
        )
    assert isinstance(result, FactorRecorded)
    return {
        "node_id": result.node_id,
        "factor": result.factor,
        "value": result.value,
        "revision": result.revision,
        "created_at": result.created_at,
    }
