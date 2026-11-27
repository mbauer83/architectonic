"""Tests for the MCP YAML normalizer.

Covers _dump_yaml_text (unit), normalize_incoming_tool_name (unit), and end-to-end
behaviour: dict/list results become YAML TextContent after install_call_tool_normalizer,
string results pass through unchanged, and prefixed tool names are resolved before dispatch.
"""

from __future__ import annotations

import asyncio

import yaml
from mcp.server.context import ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolRequestParams, TextContent

from src.infrastructure.mcp.call_tool_normalizer import (
    _dump_yaml_text,
    install_call_tool_normalizer,
    normalize_incoming_tool_name,
)

# ---------------------------------------------------------------------------
# _dump_yaml_text — unit tests
# ---------------------------------------------------------------------------


class TestDumpYamlText:
    def test_dict_round_trips(self):
        data = {"name": "Alice", "count": 3, "active": True}
        assert yaml.safe_load(_dump_yaml_text(data)) == data

    def test_list_round_trips(self):
        data = [{"id": "a", "v": 1}, {"id": "b", "v": 2}]
        assert yaml.safe_load(_dump_yaml_text(data)) == data

    def test_nested_structure(self):
        data = {"outer": {"inner": [1, 2, 3]}, "flag": False}
        assert yaml.safe_load(_dump_yaml_text(data)) == data

    def test_no_trailing_newline(self):
        assert not _dump_yaml_text({"x": 1}).endswith("\n")

    def test_returns_string(self):
        assert isinstance(_dump_yaml_text({"k": "v"}), str)

    def test_unicode_preserved(self):
        data = {"label": "ärchitecture"}
        assert yaml.safe_load(_dump_yaml_text(data)) == data


# ---------------------------------------------------------------------------
# normalize_incoming_tool_name — unit tests
# ---------------------------------------------------------------------------


class TestNormalizeToolName:
    def test_known_name_passthrough(self):
        assert normalize_incoming_tool_name("my_tool", known_tools={"my_tool"}) == "my_tool"

    def test_strips_dash_prefix(self):
        assert normalize_incoming_tool_name("server-my_tool", known_tools={"my_tool"}) == "my_tool"

    def test_strips_colon_prefix(self):
        assert normalize_incoming_tool_name("ns:my_tool", known_tools={"my_tool"}) == "my_tool"

    def test_strips_dot_prefix(self):
        assert normalize_incoming_tool_name("ns.my_tool", known_tools={"my_tool"}) == "my_tool"

    def test_strips_slash_prefix(self):
        assert normalize_incoming_tool_name("ns/my_tool", known_tools={"my_tool"}) == "my_tool"

    def test_exact_match_preferred_over_suffix(self):
        known = {"my_tool", "server-my_tool"}
        assert normalize_incoming_tool_name("server-my_tool", known_tools=known) == "server-my_tool"

    def test_unknown_name_unchanged(self):
        assert normalize_incoming_tool_name("ghost", known_tools={"other"}) == "ghost"

    def test_empty_known_tools_returns_unchanged(self):
        assert normalize_incoming_tool_name("x:tool", known_tools=set()) == "x:tool"


# ---------------------------------------------------------------------------
# install_call_tool_normalizer — end-to-end tests
# ---------------------------------------------------------------------------


def _build_test_mcp() -> MCPServer:
    m = MCPServer(name="test-normalizer")

    @m.tool(name="returns_dict")
    def returns_dict() -> dict:
        return {"status": "ok", "items": [1, 2]}

    @m.tool(name="returns_list")
    def returns_list() -> list:
        return [{"a": 1}, {"b": 2}]

    @m.tool(name="returns_str")
    def returns_str() -> str:
        return "plain string"

    @m.tool(name="takes_params")
    def takes_params(only_filter: str | None = None) -> dict:
        return {"only_filter": only_filter}

    install_call_tool_normalizer(m)
    return m


def _invoke(m: MCPServer, tool_name: str, arguments: dict | None = None):
    entry = m._lowlevel_server.get_request_handler("tools/call")
    params = CallToolRequestParams(name=tool_name, arguments=arguments or {})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,
        method="tools/call", params=params, request_id=1,
    )
    return asyncio.run(entry.handler(context, params))


class TestNormalizerEndToEnd:
    def test_dict_result_becomes_yaml_text_content(self):
        result = _invoke(_build_test_mcp(), "returns_dict")
        assert not result.is_error
        assert isinstance(result.content[0], TextContent)
        parsed = yaml.safe_load(result.content[0].text)
        assert parsed == {"status": "ok", "items": [1, 2]}

    def test_list_result_becomes_yaml_text_content(self):
        result = _invoke(_build_test_mcp(), "returns_list")
        assert not result.is_error
        assert isinstance(result.content[0], TextContent)
        assert yaml.safe_load(result.content[0].text) == [{"a": 1}, {"b": 2}]

    def test_string_result_passed_through_as_text_content(self):
        result = _invoke(_build_test_mcp(), "returns_str")
        assert not result.is_error
        text = next(c.text for c in result.content if isinstance(c, TextContent))
        assert "plain string" in text

    def test_prefixed_tool_name_normalized_before_dispatch(self):
        """A namespaced tool name like 'arch-returns_dict' resolves to 'returns_dict'."""
        result = _invoke(_build_test_mcp(), "arch-returns_dict")
        assert not result.is_error
        parsed = yaml.safe_load(result.content[0].text)
        assert parsed["status"] == "ok"

    def test_yaml_output_is_valid_yaml(self):
        result = _invoke(_build_test_mcp(), "returns_dict")
        text = result.content[0].text
        parsed = yaml.safe_load(text)
        assert isinstance(parsed, dict)

    def test_mcp_read_server_has_normalizer_installed(self):
        """The production read server should respond with YAML text for dict-returning tools."""
        from src.infrastructure.mcp import mcp_artifact_server

        entry = mcp_artifact_server.mcp_read._lowlevel_server.get_request_handler("tools/call")
        assert entry is not None
        assert entry.handler.__name__ == "_call_tool_handler"


class TestUnknownParameterRejection:
    """An unrecognized parameter must fail loud (not be silently dropped, which would let the
    tool run with defaults and return a confidently wrong result)."""

    def test_known_parameter_is_accepted(self):
        result = _invoke(_build_test_mcp(), "takes_params", {"only_filter": "x"})
        assert not result.is_error
        assert yaml.safe_load(result.content[0].text) == {"only_filter": "x"}

    def test_no_arguments_is_accepted(self):
        result = _invoke(_build_test_mcp(), "takes_params", {})
        assert not result.is_error

    def test_unknown_parameter_errors(self):
        result = _invoke(_build_test_mcp(), "takes_params", {"topic": "x"})
        assert result.is_error
        text = next(c.text for c in result.content if isinstance(c, TextContent))
        assert "Unknown parameter" in text
        assert "topic" in text

    def test_error_lists_accepted_parameters(self):
        result = _invoke(_build_test_mcp(), "takes_params", {"topic": "x"})
        text = next(c.text for c in result.content if isinstance(c, TextContent))
        assert "only_filter" in text

    def test_unknown_parameter_alongside_valid_one_still_errors(self):
        result = _invoke(_build_test_mcp(), "takes_params", {"only_filter": "x", "tpoic": "y"})
        assert result.is_error
        text = next(c.text for c in result.content if isinstance(c, TextContent))
        assert "tpoic" in text

    def test_extra_arg_to_zero_param_tool_errors(self):
        result = _invoke(_build_test_mcp(), "returns_dict", {"surprise": 1})
        assert result.is_error


class TestNullsAreOmitted:
    """R.12 — a null is a field the record does not have; neither half of a result states it."""

    def _mcp(self) -> MCPServer:
        m = MCPServer(name="test-nulls")

        @m.tool(name="returns_rows")
        def returns_rows() -> dict:
            return {"rows": [{"id": "a", "uca_type": None, "nested": {"gone": None, "kept": 1}}], "hint": None}

        @m.tool(name="returns_structured")
        def returns_structured() -> dict[str, object]:
            return {"rows": [{"id": "a", "mode": None}], "hint": None}

        # A page-class read's name, so its contract is a page and its `next_cursor` is a statement.
        @m.tool(name="assurance_list_edges")
        def a_last_page() -> dict[str, object]:
            return {"items": [{"id": "a", "mode": None}], "next_cursor": None, "total": 1}

        install_call_tool_normalizer(m)
        return m

    def test_an_unstructured_answer_states_no_null(self):
        result = _invoke(self._mcp(), "returns_rows")

        assert yaml.safe_load(result.content[0].text) == {"rows": [{"id": "a", "nested": {"kept": 1}}]}

    def test_both_halves_of_a_structured_answer_state_no_null(self):
        result = _invoke(self._mcp(), "returns_structured")

        assert yaml.safe_load(result.content[0].text) == {"rows": [{"id": "a"}]}
        assert result.structured_content == {"rows": [{"id": "a"}]}

    def test_the_last_page_still_says_it_is_the_last(self):
        result = _invoke(self._mcp(), "assurance_list_edges")

        assert result.structured_content == {"items": [{"id": "a"}], "next_cursor": None, "total": 1}
        assert yaml.safe_load(result.content[0].text)["next_cursor"] is None
