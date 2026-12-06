"""The failure-mode matrix, for an agent conducting the analysis.

`assurance_read_node` reports one failure mode's factors, which is enough to record a judgement about
a row already known. It is not enough to *run* the method, and the two gaps are the ones the method
exists to close:

* **Which rows exist.** The candidate set is a nomination — the elements a control structure already
  names — and it is every such element in the store, not only the ones an FMEA has reached, so it
  cannot be read off the failure modes that happen to exist.
* **Which cells nobody has examined.** `assurance_verify` reports an element with *no* failure modes
  (W510) and is silenced by the first one recorded, so an element with one guideword of five
  examined produces no finding anywhere. Coverage is the question, and it was invisible.

Same use case as the REST surface the GUI reads — `application.assurance.fmea_matrix` — so the grid an
agent sees and the grid a person sees cannot disagree, and neither can be asked for without an
analysis. What differs is the rendering: a tool result has a budget a page does not, so the default
here is the summary and the full grid is asked for by name — and either way one page of rows at a
time, because the grid grows with the analysis and a whole one crossed the transport's event limit.

`assurance_fmea_factors` answers for one failure mode, including one no grid shows. It is what a
judgement's digest is read from: finding a failure mode by finding its cell answered nothing for the
failure modes no cell held.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.exposure import exposure_policy_of
from src.application.assurance.fmea_failure_mode_read import (
    FailureModeFactors,
    NotAFailureMode,
    failure_mode_factors,
)
from src.application.assurance.fmea_matrix import (
    AnalysisMatrix,
    MatrixAnalysisNotFound,
    MatrixMethodMismatch,
    MatrixPageRequest,
    matrix_of_analysis,
    summary_rows,
)
from src.application.assurance.fmea_occurrence_evidence import FACTS_PER_PAGE
from src.application.response_contract import Detail
from src.application.response_shaping import project_page
from src.domain.artifact_id import canonical_entity_key
from src.domain.paging import MAX_LIMIT, PageRequest
from src.infrastructure.assurance.architecture_basis import current_architecture_basis
from src.infrastructure.mcp.assurance_mcp import _refusals
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, FMEA_MATRIX_PAGE_SIZE, page_size
from src.infrastructure.mcp.retired_argument_names import still_accepted
from src.infrastructure.mcp.tool_annotations import READ_ONLY


def register_fmea_read_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_fmea_matrix",
        description=(
            "The failure-mode matrix of one FMEA analysis: its candidate elements crossed with the "
            "five failure guidewords, one page of rows at a time. analysis_id is required — list the "
            "FMEA analyses with assurance_list_analyses(method='FMEA'); an unknown id answers "
            "not_found and an analysis of another method answers analysis_method_mismatch. Each row "
            "names the element, why it was nominated (control-structure), how many cells are "
            "answered and unanswered, and its worst action priority. A cell lists every failure "
            "mode written against its (element, guideword). Rows come in element-id order, at most "
            f"limit per answer (default {FMEA_MATRIX_PAGE_SIZE}, at most {MAX_LIMIT}); total counts every "
            "row, and next_cursor, when not null, is passed back as cursor for the next page. "
            + FIELDS_HINT +
            "detail='summary' (default): each cell reports its state — recorded, not-credible, or "
            "untouched — and, where it has failure modes, their node_ids, its action priority and "
            "whether an occurrence is being asked for at all; next_action_key names the single "
            "next action that would advance it, stated once in next_actions. Read one failure "
            "mode's factors and the basis_digest to record a judgement "
            "against with assurance_fmea_factors. detail='full': each cell carries each failure "
            "mode's factors with their basis and basis_digest, who dismissed a not-credible one and "
            "why, and an evidence_key into the answer's evidence table, which states the drafted "
            "occurrence rationale once per (element, concern class): its first facts, their total, "
            "and, while facts remain, a next_cursor that assurance_fmea_factors continues from. "
            "element_id returns only that "
            "element's row, at either detail. Use this to find what is left to analyse: "
            "assurance_verify reports an element with no failure modes at all, but says nothing "
            "about an element examined against one guideword out of five. Only the failure modes "
            "the analysis produced are placed into the grid; the candidate set is every element a "
            "control structure names. "
            + still_accepted("mode")
        ),
        annotations=READ_ONLY,
    )
    def assurance_fmea_matrix(
        analysis_id: str,
        detail: Detail = "summary",
        element_id: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        outcome = matrix_of_analysis(
            analysis_id,
            store=ctx.store,
            policy=exposure_policy_of(ctx),
            read_basis=current_architecture_basis,
            page=MatrixPageRequest(
                only_elements=(
                    None if element_id is None else frozenset({canonical_entity_key(element_id)})
                ),
                limit=page_size("assurance_fmea_matrix", limit),
                cursor=cursor,
            ),
        )
        match outcome:
            case MatrixAnalysisNotFound():
                return _refusals.not_found(analysis_id, path="analysis_id")
            case MatrixMethodMismatch(actual_method=actual_method):
                return _refusals.not_an_fmea_analysis(analysis_id, actual_method)
            case AnalysisMatrix() as matrix:
                return project_page(_rendered(matrix, detail), fields, rows="rows")

    @server.tool(
        name="assurance_fmea_factors",
        description=(
            "One failure mode's factors, read directly by its node_id: each factor's effective value, whether it "
            "is derived or asserted, and the basis_digest a judgement must be recorded against — "
            "pass that digest to assurance_set_fmea_factor. Also its action priority, whether an "
            "occurrence is being asked for at all, the single next action that would advance it, "
            "and the occurrence evidence: the facts the architecture model holds about its element, "
            f"one page at a time — at most limit facts per answer (default {FACTS_PER_PAGE}, at most "
            f"{MAX_LIMIT}), in rationale_draft, one per line; its total counts every fact, and its "
            "next_cursor, stated while facts remain, is passed back as cursor for the next page. The factors and "
            "digests are the same on every page: a digest is of every fact. detail is still accepted, "
            "for one release, and no longer changes the answer. "
            "Answers for every failure mode, including one no matrix shows; placement says where it "
            "stands — in-grid (shares_cell_with names the other failure modes of its analysis at "
            "the same element and guideword), unbound (bound to no element), no-guideword (its "
            "failure_type is not a guideword), or not-nominated (no control structure names its "
            "element). A node that is not a visible failure mode answers not_a_failure_mode."
        ),
        annotations=READ_ONLY,
    )
    def assurance_fmea_factors(
        node_id: str,
        limit: int | None = None,
        cursor: str | None = None,
        detail: Detail = "summary",
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        outcome = failure_mode_factors(
            node_id,
            store=ctx.store,
            policy=exposure_policy_of(ctx),
            read_basis=current_architecture_basis,
        )
        match outcome:
            case NotAFailureMode():
                return _refusals.not_a_failure_mode(node_id)
            case FailureModeFactors() as factors:
                return factors.report(PageRequest(limit=limit, cursor=cursor))


def _rendered(matrix: AnalysisMatrix, detail: Detail) -> dict[str, object]:
    """One page, in the rendering asked for. The summary cites no evidence, so it carries no table."""
    full = detail == "full"
    return {
        "analysis_id": matrix.analysis_id,
        "detail": detail,
        "rows": list(matrix.rows) if full else summary_rows(matrix.rows),
        "total": matrix.total,
        "next_cursor": matrix.next_cursor,
        "next_actions": matrix.next_actions,
        **({"evidence": dict(matrix.evidence)} if full else {}),
    }
