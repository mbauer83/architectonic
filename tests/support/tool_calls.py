"""A tool call as a mount takes it from a principal: decided and bound by the mounts' middleware, then run by
the mount's own call handler — the road a call over MCP travels, without a client session."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolRequestParams
from starlette.requests import Request

from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp.operation_server import enforce_tool_access
from tests.support.access_fixtures import ServedAccounts


def called_as(
    accounts: ServedAccounts, principal: Any, mount: Any, tool: str, arguments: dict[str, Any], root: Path,
) -> str:
    """Everything the call answered, as JSON; a refusal by the decision as `refused …`."""
    request = Request({"type": "http", "app": accounts.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    params = {"name": tool, "arguments": {**arguments, "repo_root": str(root)}}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params=params, request_id=1, request=request,
    )
    entry = mount._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=params["arguments"]))

    try:
        answer = asyncio.run(enforce_tool_access(context, the_tool))
    except MCPError as refusal:
        return f"refused {refusal} {refusal.data}"
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return json.dumps(wire, sort_keys=True)
