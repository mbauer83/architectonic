"""A12 — `detail` is the one word for how much of a record a tool answers; `mode` and `return_mode`
are still accepted, for one release, and mean `detail`.

Through the shared `tools/call` handler, because that is where the older names are mapped: a test
calling the tool function directly would pass whatever name the function happens to take.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from mcp.server.lowlevel.server import ServerRequestContext
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.types import CallToolRequestParams, CallToolResult, TextContent

from src.application.response_contract import Detail
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.mcp.retired_argument_names import (
    RETIRED_ARGUMENT_NAMES,
    ConflictingArgumentNames,
    current_argument_names,
)

#: The tools whose summary/full argument was renamed, and the name each took before.
_RENAMED = {
    "artifact_query_read_artifact": "mode",
    "assurance_fmea_matrix": "mode",
    "artifact_verify": "return_mode",
    "artifact_bulk_write": "return_mode",
}


def _invoke(server: MCPServer, name: str, arguments: dict[str, Any]) -> CallToolResult:
    entry = server._lowlevel_server.get_request_handler("tools/call")
    params = CallToolRequestParams(name=name, arguments=arguments)
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,
        method="tools/call", params=params, request_id=1,
    )
    return asyncio.run(entry.handler(context, params))


def _text(result: CallToolResult) -> str:
    return next(block.text for block in result.content if isinstance(block, TextContent))


def _probe() -> MCPServer:
    server = MCPServer(name="detail-probe")

    @server.tool(name="artifact_query_read_artifact")
    def read(artifact_id: str, detail: Detail = "summary") -> dict[str, object]:
        return {"artifact_id": artifact_id, "detail": detail}

    # A tool whose `mode` is its own argument — an observed or hypothesised scenario — keeps it.
    @server.tool(name="assurance_create_node")
    def create(name: str, mode: str | None = None) -> dict[str, object]:
        return {"name": name, "mode": mode}

    install_call_tool_normalizer(server)
    return server


class TestThroughTheHandler:
    @pytest.mark.parametrize("retired", sorted(RETIRED_ARGUMENT_NAMES))
    def test_a_retired_name_means_detail(self, retired: str) -> None:
        """Fails without the mapping: the handler refuses an argument the tool does not declare."""
        answered = _invoke(_probe(), "artifact_query_read_artifact", {"artifact_id": "A@1.x", retired: "full"})

        assert not answered.is_error, _text(answered)
        assert yaml.safe_load(_text(answered)) == {"artifact_id": "A@1.x", "detail": "full"}

    def test_detail_itself_is_unchanged(self) -> None:
        answered = _invoke(_probe(), "artifact_query_read_artifact", {"artifact_id": "A@1.x", "detail": "full"})

        assert yaml.safe_load(_text(answered))["detail"] == "full"

    def test_both_names_at_once_are_refused_naming_both(self) -> None:
        answered = _invoke(
            _probe(), "artifact_query_read_artifact", {"artifact_id": "A@1.x", "mode": "full", "detail": "summary"},
        )

        assert answered.is_error
        assert "'mode'" in _text(answered) and "'detail'" in _text(answered)

    def test_a_tool_whose_own_argument_is_mode_keeps_it(self) -> None:
        answered = _invoke(_probe(), "assurance_create_node", {"name": "LS-1", "mode": "observed"})

        assert yaml.safe_load(_text(answered)) == {"name": "LS-1", "mode": "observed"}


class TestTheMapping:
    def test_it_renames_only_where_the_tool_takes_detail_and_not_the_old_name(self) -> None:
        assert current_argument_names("t", {"mode": "full"}, frozenset({"detail"})) == {"detail": "full"}
        assert current_argument_names("t", {"mode": "x"}, frozenset({"mode", "detail"})) == {"mode": "x"}
        assert current_argument_names("t", {"mode": "x"}, frozenset({"name"})) == {"mode": "x"}

    def test_a_call_naming_both_is_a_conflict(self) -> None:
        with pytest.raises(ConflictingArgumentNames):
            current_argument_names("t", {"return_mode": "full", "detail": "ids"}, frozenset({"detail"}))


@pytest.fixture(scope="module")
def parameters() -> dict[str, set[str]]:
    """Every registered tool's parameters, across the four mounts."""
    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
    from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write

    return {
        tool.name: set((tool.parameters or {}).get("properties") or {})
        for server in (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
        for tool in server._tool_manager.list_tools()
    }


class TestTheRegisteredTools:

    def test_each_renamed_tool_takes_detail_and_not_its_old_name(self, parameters: dict[str, set[str]]) -> None:
        wrong = {
            name: sorted(parameters.get(name, set()) & {"detail", retired})
            for name, retired in _RENAMED.items()
            if name in parameters and ("detail" not in parameters[name] or retired in parameters[name])
        }

        assert wrong == {}

    def test_no_tool_takes_detail_beside_a_retired_name(self, parameters: dict[str, set[str]]) -> None:
        """Both at once would make the older name ambiguous: the mapping would leave it alone."""
        retired = set(RETIRED_ARGUMENT_NAMES)
        both = sorted(name for name, taken in parameters.items() if "detail" in taken and taken & retired)

        assert both == []
