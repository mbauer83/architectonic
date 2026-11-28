"""A read's response class and budget, and where an undeclared one is refused.

The declarations live in the route-policy row and the MCP read-tool row; both refuse to load without
one, so the refusals are tested here rather than trusted.
"""

from __future__ import annotations

import logging

import pytest
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.response_contract import (
    CLASS_BUDGETS,
    EXPORT,
    ITEM,
    PAGE,
    BudgetOverride,
    ResponseContract,
    ResponseContractError,
    observe_response_size,
)
from src.infrastructure.mcp.operation_server import OperationServer
from src.infrastructure.mcp.read_tool_responses import FMEA_MATRIX_PAGE_SIZE, page_size, tool_response
from src.infrastructure.mcp.tool_annotations import LOCAL_WRITE, READ_ONLY
from src.infrastructure.rest.route_policy import MEDIA, STREAM, RoutePolicyError, RouteRow


class TestAContract:
    def test_the_class_budget_applies_unless_overridden(self) -> None:
        assert PAGE.budget_on("mcp") == CLASS_BUDGETS["page"].mcp
        widened = ResponseContract("item", BudgetOverride(1_000_000, "the layout geometry of a large diagram"))
        assert widened.budget_on("rest") == 1_000_000

    def test_an_export_is_not_budgeted_on_rest(self) -> None:
        assert EXPORT.budget_on("rest") is None

    def test_an_override_needs_a_reason(self) -> None:
        with pytest.raises(ResponseContractError):
            BudgetOverride(1_000_000, "")

    def test_only_a_page_has_a_page_size(self) -> None:
        with pytest.raises(ResponseContractError):
            ResponseContract("item", default_page_size=10)

    def test_a_page_size_is_a_page_the_house_would_serve(self) -> None:
        with pytest.raises(ResponseContractError):
            PAGE.with_page_size(10_000)


class TestObserving:
    def test_an_answer_over_its_budget_is_a_warning_and_nothing_more(self, caplog: pytest.LogCaptureFixture) -> None:
        budget = ITEM.budget_on("mcp")
        assert budget is not None
        with caplog.at_level(logging.DEBUG, logger="arch.response_budget"):
            measured = observe_response_size("artifact_query_read_artifact", "mcp", ITEM, budget + 1)

        assert measured.over_budget
        assert [record.levelno for record in caplog.records] == [logging.WARNING]

    def test_an_answer_within_it_is_recorded_quietly(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG, logger="arch.response_budget"):
            measured = observe_response_size("artifact_query_read_artifact", "mcp", ITEM, 10)

        assert not measured.over_budget
        assert [record.levelno for record in caplog.records] == [logging.DEBUG]


class TestARouteRow:
    def test_a_get_without_a_class_does_not_load(self) -> None:
        with pytest.raises(RoutePolicyError, match="declares its response class"):
            RouteRow("GET", "/api/entities", "collection", "entities_list_entities", "typed")

    def test_a_write_that_mutates_nothing_is_a_read(self) -> None:
        with pytest.raises(RoutePolicyError, match="declares its response class"):
            RouteRow("POST", "/api/diagrams/preview", "operation", "diagrams_preview_diagram", "typed")

    def test_a_write_answers_its_receipt_unless_it_says_otherwise(self) -> None:
        row = RouteRow(
            "POST", "/api/entities", "collection", "entities_create_entity", "typed", mutation_domain="repository",
        )
        assert row.response_contract == ITEM

    def test_a_stream_declares_none(self) -> None:
        with pytest.raises(RoutePolicyError, match="stream"):
            RouteRow("GET", "/api/events", "stream", "events_stream_events", STREAM, response=ITEM)

    def test_a_media_answer_is_an_export(self) -> None:
        with pytest.raises(RoutePolicyError, match="export"):
            RouteRow(
                "GET", "/api/icons/{artifact_id}/image", "subresource", "icons_read_icon_image", MEDIA,
                identity_parameters=("artifact_id",), response=ITEM,
            )


class TestAReadTool:
    def test_a_read_tool_without_a_row_is_not_registered(self) -> None:
        server = OperationServer(name="probe")

        def artifact_query_stats() -> dict[str, object]:
            return {}

        server.add_tool(artifact_query_stats, annotations=READ_ONLY)
        assert "artifact_query_stats" in {tool.name for tool in server._tool_manager.list_tools()}

    def test_an_undeclared_read_is_refused_at_registration(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from src.infrastructure.mcp import read_tool_responses

        monkeypatch.setattr(read_tool_responses, "READ_TOOL_RESPONSES", {})
        server = OperationServer(name="probe")

        def artifact_query_stats() -> dict[str, object]:
            return {}

        with pytest.raises(LookupError, match="read_tool_responses"):
            server.add_tool(artifact_query_stats, annotations=READ_ONLY)

    def test_a_write_tool_needs_no_row_and_answers_a_receipt(self) -> None:
        server: MCPServer = OperationServer(name="probe")

        def artifact_create_entity() -> dict[str, object]:
            return {}

        server.add_tool(artifact_create_entity, annotations=LOCAL_WRITE)
        assert tool_response("artifact_create_entity") == ITEM

    def test_a_read_with_its_own_page_size_serves_it_when_none_is_asked_for(self) -> None:
        assert page_size("assurance_fmea_matrix", None) == FMEA_MATRIX_PAGE_SIZE
        assert page_size("assurance_fmea_matrix", 7) == 7


def test_only_an_item_or_a_catalog_is_sized_by_something_other_than_the_model() -> None:
    from src.application.response_contract import CATALOG, PAGE, SIZED_BY_THE_WORKING_TREE

    assert CATALOG.sized_by_what(SIZED_BY_THE_WORKING_TREE).sized_by == SIZED_BY_THE_WORKING_TREE
    with pytest.raises(ResponseContractError):
        PAGE.sized_by_what(SIZED_BY_THE_WORKING_TREE)


def test_the_sync_changes_are_sized_by_the_working_tree() -> None:
    from src.application.response_contract import SIZED_BY_THE_WORKING_TREE
    from src.infrastructure.rest.route_policy import BY_OPERATION

    contract = BY_OPERATION["sync_read_sync_changes"].response_contract
    assert contract is not None and contract.response_class == "catalog"
    assert contract.sized_by == SIZED_BY_THE_WORKING_TREE
