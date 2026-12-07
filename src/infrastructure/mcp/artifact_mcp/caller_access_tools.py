"""Read the authenticated caller's access through MCP."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context, MCPServer  # type: ignore[import-not-found]

from src.application.access.acting import acting_principal
from src.infrastructure.backend.caller_access import caller_access
from src.infrastructure.identity.runtime import single_user_access
from src.infrastructure.mcp.tool_annotations import READ_ONLY
from src.infrastructure.rest.dependencies import access_dependency


def register_caller_access_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        name="artifact_query_caller_access",
        title="Artifact Query: Caller Access",
        description=(
            "Read who this MCP call acts as, the engagement it addresses, the engagements it can read, "
            "its direct and group role assignments, and its effective read and write permissions. "
            "The permission mask includes the limits of the credential used for this call."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_caller_access(ctx: Context[Any, Any]) -> dict[str, Any]:
        request = ctx.request_context.request
        access = access_dependency(request) if request is not None else single_user_access()
        return caller_access(access, acting_principal())
