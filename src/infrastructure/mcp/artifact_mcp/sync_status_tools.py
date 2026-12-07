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
            "sync health, and which work the current sync state allows."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )(get_sync_status)
