"""The assurance store's node and edge listings, as MCP read tools.

Both are pages (`src.domain.paging`) over `src.application.assurance.node_listing`, the use case the
REST listings answer from too, so a filter, an exposure rule and a cursor mean the same on both. A
row names; `assurance_read_node` describes.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance.exposure import exposure_policy_of
from src.application.assurance.node_listing import (
    EdgeFilter,
    NodeFilter,
    edge_row,
    list_visible_edges,
    list_visible_nodes,
    node_row,
)
from src.application.assurance.node_sorting import MOST_RECENTLY_UPDATED_FIRST
from src.application.response_shaping import page_body, project_page
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, PageRequest
from src.infrastructure.assurance.architecture_basis import current_architecture_basis
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY


def register_node_list_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_list_nodes",
        description=(
            "List assurance entities (losses, hazards, UCAs, constraints, etc.), one page at a time. "
            "Filter by node_type, status, concern_class, tlp, binding_status or analysis_id; unassigned=true keeps "
            "only nodes that record no engagement; arch_artifact_id keeps only nodes that hold a reference to that "
            "architecture artifact (what the store says about one element). "
            "sort: updated_at (default) | created_at | name | node_type; order: desc (default) | asc. "
            f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); total counts every "
            "matching node you may see, and next_cursor, when not null, is passed back as cursor for "
            "the next page. A row names the node; assurance_read_node describes it. " + FIELDS_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_list_nodes(
        node_type: str | None = None,
        status: str | None = None,
        concern_class: str | None = None,
        tlp: str | None = None,
        binding_status: str | None = None,
        analysis_id: str | None = None,
        unassigned: bool = False,
        arch_artifact_id: str | None = None,
        sort: str = MOST_RECENTLY_UPDATED_FIRST[0],
        order: str = MOST_RECENTLY_UPDATED_FIRST[1],
        limit: int | None = None,
        cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        policy = exposure_policy_of(ctx)
        listing = list_visible_nodes(
            ctx.store, policy,
            NodeFilter(
                node_type=node_type, status=status, concern_class=concern_class, tlp=tlp,
                binding_status=binding_status or None, analysis_id=analysis_id, unassigned=unassigned,
                arch_artifact_id=arch_artifact_id or None,
            ),
            sort=sort, order=order,
            page=PageRequest(limit=page_size("assurance_list_nodes", limit), cursor=cursor),
            read_identity=lambda: current_architecture_basis().identity,
        )
        return project_page({
            **page_body(listing.page),
            "items": [node_row(node) for node in listing.page.items],
            "visibility_limited": policy.scope().visibility_limited,
        }, fields)

    @server.tool(
        name="assurance_list_edges",
        description=(
            "List assurance connections whose both ends you may see, by edge id, one page at a time. "
            "Filter by source_id, target_id, or conn_type; among takes a list of node ids and keeps "
            "the connections with both ends in it, those between two neighbours of a node included. "
            f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); next_cursor, when not "
            "null, is passed back as cursor for the next page. " + FIELDS_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_list_edges(
        source_id: str | None = None,
        target_id: str | None = None,
        conn_type: str | None = None,
        among: list[str] | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        policy = exposure_policy_of(ctx)
        listing = list_visible_edges(
            ctx.store, policy,
            EdgeFilter(
                source_id=source_id, target_id=target_id, conn_type=conn_type,
                among=None if among is None else frozenset(among),
            ),
            page=PageRequest(limit=page_size("assurance_list_edges", limit), cursor=cursor),
        )
        return project_page(
            {**page_body(listing.page), "items": [edge_row(edge) for edge in listing.page.items]}, fields,
        )
