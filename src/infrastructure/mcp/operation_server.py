"""Attach the catalog identity at the registration point shared by all four MCP mounts."""

from collections.abc import Callable

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp_types import Icon, ToolAnnotations

from src.application.operations import CATALOG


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
