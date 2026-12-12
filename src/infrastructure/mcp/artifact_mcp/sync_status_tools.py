"""Read the addressed repositories' sync state through MCP."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.infrastructure.backend.sync_status_cache import get_sync_status
from src.infrastructure.mcp.tool_annotations import READ_ONLY


def register_sync_status_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_query_sync_status",
        title="Artifact Query: Sync Status",
        description=(
            "Read sync status for the addressed engagement and its enterprise baseline. "
            "Reports uncommitted changes, the enterprise branch and review state when configured, "
            "sync health, and which work the current sync state allows. Each repository's `upstream` says how "
            "many commits the clone is ahead of and behind the branch it tracks (null where it tracks none); "
            "an enterprise clone ahead of its remote on main blocks enterprise sync until those commits are "
            "published or dropped."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )(get_sync_status)
