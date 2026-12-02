"""Assurance completeness and argument MCP tools: the method checks and the GSN draft.

Tools registered on arch-assurance-read:
  assurance_stpa_complete     — STPA coverage profile check
  assurance_cast_complete     — CAST coverage profile check
  assurance_grc_complete      — GRC control-coverage-complete check
  assurance_draft_gsn         — scaffold GSN argument structure from store content
  assurance_case_completeness — argument-completeness check

Each reads the graph the session may see (`AssuranceContext.exposed_graph`) and never the store, so a gap
names only a node the session could list, and each answer says through ``visibility_limited`` whether that
graph is partial (`application.assurance.exposed_graph`).
"""

from __future__ import annotations

from collections.abc import Callable

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.exposed_graph import ExposedGraph, exposed_baselines
from src.application.assurance.exposure import exposure_policy_of
from src.application.response_shaping import project_page
from src.application.verification.case_draft import draft_gsn, run_case_completeness
from src.application.verification.cast_complete import run_cast_complete
from src.application.verification.completeness_page import completeness_page
from src.application.verification.grc_complete import run_grc_complete
from src.application.verification.gsn_draft_page import gsn_draft_page
from src.application.verification.stpa_complete import run_stpa_complete
from src.domain.paging import PageRequest
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext, get_assurance_context
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, PAGE_HINT, page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY

#: Said the same way on all three completeness profiles, because it is the same decision. The
#: application layer has taken `analysis_id` throughout; only the tool surface was dropping it, so an
#: agent could ask "is this analysis complete?" of the store and never of the analysis.
_SCOPED_TO_ONE_ANALYSIS = (
    " Pass `analysis_id` to check one analysis rather than the whole store: a completeness profile is"
    " defined per unit of work, so a store holding several answers with gaps belonging to none of"
    " them. checks gives every check's verdict and gap_count; items is one page of the gaps, one row"
    " per (check, node). " + PAGE_HINT + FIELDS_HINT
)

#: What every answer here says about the graph it was computed over.
_OVER_WHAT_YOU_MAY_SEE = (
    " Computed over the nodes and edges you may see; visibility_limited says whether that is less than"
    " the scope asked for."
)

Report = Callable[[AssuranceContext, ExposedGraph, str | None], dict[str, object]]
Shaper = Callable[[dict[str, object], PageRequest], dict[str, object]]


def _paged(ctx: AssuranceContext, tool: str, report: Report, shaper: Shaper) -> Callable[..., dict[str, object]]:
    """The tool body every check shares: the session's graph, the check over it, one page of its gaps."""

    def answer(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        graph = ctx.exposed_graph(analysis_id=analysis_id)
        page = PageRequest(limit=page_size(tool, limit), cursor=cursor)
        shaped = shaper(report(ctx, graph, analysis_id), page)
        return project_page({**shaped, "visibility_limited": graph.visibility_limited}, fields)

    return answer


def _stpa(_ctx: AssuranceContext, graph: ExposedGraph, _analysis_id: str | None) -> dict[str, object]:
    return run_stpa_complete(graph)


def _grc(_ctx: AssuranceContext, graph: ExposedGraph, _analysis_id: str | None) -> dict[str, object]:
    return run_grc_complete(graph)


def _cast(ctx: AssuranceContext, graph: ExposedGraph, analysis_id: str | None) -> dict[str, object]:
    baselines = exposed_baselines(ctx.store, ctx.archive, exposure_policy_of(ctx), analysis_id=analysis_id)
    return run_cast_complete(graph, baselines)


def _draft(_ctx: AssuranceContext, graph: ExposedGraph, _analysis_id: str | None) -> dict[str, object]:
    return draft_gsn(graph)


def _case(_ctx: AssuranceContext, graph: ExposedGraph, _analysis_id: str | None) -> dict[str, object]:
    return run_case_completeness(graph)


_TOOLS: tuple[tuple[str, str, Report, Shaper], ...] = (
    (
        "assurance_stpa_complete",
        "Run the stpa-basic-complete coverage profile check on the assurance store. "
        "Checks: every hazard has ≥1 leads-to loss; every UCA has ≥1 concerns control-action "
        "AND ≥1 leads-to hazard; every loss-scenario explains ≥1 UCA or ≥1 hazard; every UCA and "
        "loss-scenario has ≥1 derives constraint. Returns gap counts and node IDs for each check."
        + _SCOPED_TO_ONE_ANALYSIS,
        _stpa, completeness_page,
    ),
    (
        "assurance_cast_complete",
        "Run the cast-complete coverage profile check. "
        "Fails if any incident exists without a sealed analysis_baseline. "
        "Also checks: every incident has ≥1 investigates edge; every corrective-action "
        "has ≥1 derives edge to a constraint. Returns gap counts per check."
        + _SCOPED_TO_ONE_ANALYSIS,
        _cast, completeness_page,
    ),
    (
        "assurance_grc_complete",
        "Run the grc-control-coverage-complete profile check. "
        "Checks: every obligation has ≥1 complies-with constraint; "
        "every risk has a treatment attribute; every risk has an accountable-for owner. "
        "Returns gap counts per check."
        + _SCOPED_TO_ONE_ANALYSIS,
        _grc, completeness_page,
    ),
    (
        "assurance_draft_gsn",
        "Scaffold a GSN (Goal Structuring Notation) argument structure from the assurance store. "
        "Queries losses, hazards, assurance-constraints, and evidenced-by edges to return a structured "
        "GSN dict with: top_goal (overall safety/security claim), sub_goals (one per hazard), "
        "strategies (constraint-derivation argument per hazard), solutions (evidence artifacts), "
        "and gaps (constraints without evidence, hazards without constraints). top_goal and the "
        "strategy_description every strategy shares are stated once; items is one page of the "
        "sub-goals, strategies and solutions; gap_counts counts the gaps, which "
        "assurance_case_completeness lists. " + PAGE_HINT + FIELDS_HINT,
        _draft, gsn_draft_page,
    ),
    (
        "assurance_case_completeness",
        "Run argument-completeness checks for an assurance case. "
        "Checks: every assurance-constraint has ≥1 evidenced-by edge; "
        "every hazard has ≥1 constraint via the UCA derives chain; "
        "every loss has ≥1 hazard via leads-to. checks gives each verdict and gap_count; items is "
        "one page of the gaps, one row per (check, node). " + PAGE_HINT + FIELDS_HINT,
        _case, completeness_page,
    ),
)


def register_completeness_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()
    for name, description, report, shaper in _TOOLS:
        server.tool(name=name, description=description + _OVER_WHAT_YOU_MAY_SEE, annotations=READ_ONLY)(
            _paged(ctx, name, report, shaper),
        )
