"""Every tool the four MCP mounts register in this process, by name.

A mount whose capability is absent (the assurance tools without their store) registers what it can;
a gate reading this judges the tools that are there.
"""

from __future__ import annotations

from typing import Any


def registered_mcp_tools() -> dict[str, Any]:
    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write  # noqa: PLC0415
    from src.infrastructure.mcp.mcp_assurance_server import (  # noqa: PLC0415
        mcp_assurance_read,
        mcp_assurance_write,
    )

    return {
        tool.name: tool
        for server in (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
        for tool in server._tool_manager.list_tools()  # noqa: SLF001
    }
