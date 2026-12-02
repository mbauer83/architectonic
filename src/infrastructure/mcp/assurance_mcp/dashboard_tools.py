"""Assurance dashboard + assurance-case MCP tools.

Tools registered on arch-assurance-read:
  assurance_risk_register     — query view over risk entities with treatment + owner status
  assurance_coverage          — coverage/gap summary dashboard across all concerns
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.queries import coverage_page, risk_register_page
from src.application.response_shaping import project_page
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
        graph = ctx.exposed_graph(analysis_id=analysis_id)
        return project_page(risk_register_page(
            graph.nodes, graph.edges, PageRequest(limit=page_size("assurance_risk_register", limit), cursor=cursor),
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
        graph = ctx.exposed_graph(analysis_id=analysis_id)
        return project_page(coverage_page(
            graph.nodes, graph.edges, PageRequest(limit=page_size("assurance_coverage", limit), cursor=cursor),
        ), fields)
