"""Assurance dashboard + assurance-case MCP tools.

Tools registered on arch-assurance-read:
  assurance_risk_register     — query view over risk entities with treatment + owner status
  assurance_coverage          — coverage/gap summary dashboard across all concerns
  assurance_draft_gsn         — scaffold GSN argument structure from store content
  assurance_case_completeness — argument-completeness check
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.queries import coverage_page, risk_register_page
from src.application.response_shaping import project_page
from src.application.verification.completeness_page import completeness_page
from src.domain.paging import PageRequest
from src.infrastructure.mcp.assurance_mcp.context import ANALYSIS_SCOPE_HINT, get_assurance_context
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, PAGE_HINT, page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY


def register_dashboard_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_risk_register",
        description=(
            "Return a tabular view of all risk entities with their treatment, owner status, "
            "linked hazards/loss-scenarios (via assesses), and treating constraints (via treated-by). "
            "Useful for the GRC risk register view (US8). One page of risks at a time, by id. "
            + PAGE_HINT + FIELDS_HINT
            + ANALYSIS_SCOPE_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_risk_register(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        nodes, edges = ctx.exposed_graph(analysis_id=analysis_id)
        return project_page(risk_register_page(
            nodes, edges, PageRequest(limit=page_size("assurance_risk_register", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_coverage",
        description=(
            "Return a coverage/gap summary across the assurance store: "
            "constraints without evidence, hazards without constraints, "
            "obligations without constraints, risks without treatment, "
            "unbound-pending CSNs, and orphan corrective-actions. "
            "Use this dashboard to identify where analysis is incomplete. items is one page of "
            "gaps, one row per (category, node); counts gives every category's size over the whole "
            "store. "
            + PAGE_HINT + FIELDS_HINT
            + ANALYSIS_SCOPE_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_coverage(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        nodes, edges = ctx.exposed_graph(analysis_id=analysis_id)
        return project_page(coverage_page(
            nodes, edges, PageRequest(limit=page_size("assurance_coverage", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_draft_gsn",
        description=(
            "Scaffold a GSN (Goal Structuring Notation) argument structure from the assurance store. "
            "Queries losses, hazards, assurance-constraints, and evidenced-by edges to return a structured "
            "GSN dict with: top_goal (overall safety/security claim), sub_goals (one per hazard), "
            "strategies (constraint-derivation argument per hazard), solutions (evidence artifacts), "
            "and gaps (constraints without evidence, hazards without constraints). top_goal and the "
            "strategy_description every strategy shares are stated once; items is one page of the "
            "sub-goals, strategies and solutions; gap_counts counts the gaps, which "
            "assurance_case_completeness lists. " + PAGE_HINT + FIELDS_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_draft_gsn(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.case_draft import draft_gsn_from_store  # noqa: PLC0415
        from src.application.verification.gsn_draft_page import gsn_draft_page  # noqa: PLC0415

        return project_page(gsn_draft_page(
            draft_gsn_from_store(ctx.store, analysis_id=analysis_id),
            PageRequest(limit=page_size("assurance_draft_gsn", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_case_completeness",
        description=(
            "Run argument-completeness checks for an assurance case. "
            "Checks: every assurance-constraint has ≥1 evidenced-by edge; "
            "every hazard has ≥1 constraint via the UCA derives chain; "
            "every loss has ≥1 hazard via leads-to. checks gives each verdict and gap_count; items is "
            "one page of the gaps, one row per (check, node). " + PAGE_HINT + FIELDS_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_case_completeness(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.case_draft import run_case_completeness  # noqa: PLC0415

        return project_page(completeness_page(
            run_case_completeness(ctx.store, analysis_id=analysis_id),
            PageRequest(limit=page_size("assurance_case_completeness", limit), cursor=cursor),
        ), fields)
