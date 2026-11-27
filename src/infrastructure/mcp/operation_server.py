"""Attach the catalog identity at the registration point shared by all four MCP mounts.

A read-only tool also needs its response class (`read_tool_responses`) to be registered at all, so a
new read cannot arrive without saying how large its answer may be.
"""

from collections.abc import Callable

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp_types import Icon, ToolAnnotations

from src.application.operations import CATALOG
from src.infrastructure.mcp.read_tool_responses import read_tool_response


class OperationServer(MCPServer):
    def add_tool(
        self,
        fn: Callable[..., object],
        name: str | None = None,
        title: str | None = None,
        description: str | None = None,
        annotations: ToolAnnotations | None = None,
        icons: list[Icon] | None = None,
        meta: dict[str, object] | None = None,
        structured_output: bool | None = None,
    ) -> None:
        tool_name = name or fn.__name__
        operation = CATALOG.by_tool[tool_name]
        if annotations is not None and annotations.read_only_hint:
            read_tool_response(tool_name)
        super().add_tool(
            fn,
            name=tool_name,
            title=title,
            description=description,
            annotations=annotations,
            icons=icons,
            meta={**(meta or {}), "operation_id": operation.operation_id},
            structured_output=structured_output,
        )
