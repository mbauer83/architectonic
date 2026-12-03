"""A tool call as a client is answered it: through a session, where the response budget is applied.

`server.call_tool` runs the tool and bypasses the `tools/call` handler, and with it the budget, the
argument check and the in-band refusals — so a test of what a client receives calls through here.
"""

from __future__ import annotations

from typing import Any

import anyio
from mcp import ClientSession
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.shared.memory import create_client_server_memory_streams
from mcp.types import CallToolResult, TextContent

from src.domain.yaml_documents import parse_yaml


def call_as_a_client(server: MCPServer, tool: str, **arguments: object) -> CallToolResult:
    """The result `server` sends a client for one call of `tool`, over in-memory streams."""
    answered: dict[str, CallToolResult] = {}

    async def session() -> None:
        lowlevel = server._lowlevel_server  # noqa: SLF001
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            async with anyio.create_task_group() as group:
                group.start_soon(
                    lambda: lowlevel.run(
                        server_streams[0], server_streams[1], lowlevel.create_initialization_options(),
                    ),
                )
                async with ClientSession(client_streams[0], client_streams[1]) as client:
                    await client.initialize()
                    answered["result"] = await client.call_tool(tool, arguments)
                group.cancel_scope.cancel()

    anyio.run(session)
    return answered["result"]


def answer_as_a_client(server: MCPServer, tool: str, **arguments: object) -> dict[str, Any]:
    """The structured answer of one call, or the refusal it was sent in band (`{"error": …}`)."""
    result = call_as_a_client(server, tool, **arguments)
    if result.is_error:
        refused = parse_yaml(next(block.text for block in result.content if isinstance(block, TextContent)))
        return dict(refused) if isinstance(refused, dict) else {"error": refused}
    return dict(result.structured_content or {})
