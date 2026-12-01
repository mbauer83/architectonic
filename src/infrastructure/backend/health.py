"""`/health`: whether the backend serves.

It is public, so a load balancer can ask it without a credential. Where accounts are served it says that
the backend serves and nothing else: how many tools of which names it offers is for those who may use them
(row 9.1). A single-user backend, reached from its own machine, says that as well.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write
from src.infrastructure.rest.dependencies import access_dependency


async def health_check(request: Request) -> JSONResponse:
    if access_dependency(request).identity is not None:
        return JSONResponse({"status": "ok"})
    managers = {
        "read_tools": mcp_read, "write_tools": mcp_write,
        "assurance_read_tools": mcp_assurance_read, "assurance_write_tools": mcp_assurance_write,
    }
    counts = {key: mgr._tool_manager.list_tools() for key, mgr in managers.items()}  # type: ignore[attr-defined]
    structured = [tool.name for tool in counts["read_tools"] if tool.output_schema is not None]
    return JSONResponse({
        "status": "ok",
        **{key: len(tools) for key, tools in counts.items()},
        "structured_output_tools": len(structured),
        "structured_output_tool_names": structured,
    })
