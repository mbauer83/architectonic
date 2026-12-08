"""B202 — a read sized by the caller's request is budgeted per item the request asks for.

A scaffold of the entities named, the record of the batch submitted: each answers what it was asked,
so a truncating budget would answer less than the request. Its budget is the class's and so much more
for each requested item, counted from the call's own arguments; past that it is still refused.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.response_contract import (
    ITEM,
    BudgetOverride,
    PerRequestedItem,
    ResponseContract,
    ResponseContractError,
)
from src.infrastructure.mcp import call_tool_normalizer
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.mcp.read_tool_responses import tool_response
from src.infrastructure.write.operation_registry import OperationRegistry, operation_registry
from tests.support.mcp_client_session import answer_as_a_client

_ROW = "x" * 400
_REASON = "each named entity is one row, about eight hundred bytes over both halves"


def _named(arguments: Mapping[str, object]) -> int:
    named = arguments.get("entity_ids")
    return len(named) if isinstance(named, list) else 0


#: 1 KB for the answer's frame, 1 KB for each entity named.
_PER_ENTITY = ResponseContract("item", BudgetOverride(1024, "a frame chosen by the test")).sized_by_the_request(
    PerRequestedItem(1024, _REASON, _named),
)


def _server(rows_per_entity: int) -> MCPServer:
    server = MCPServer(name="request-sized-probe")

    @server.tool(name="artifact_diagram_scaffold", structured_output=True)
    def scaffold(entity_ids: list[str]) -> dict[str, object]:
        return {"rows": [f"{entity}:{_ROW}" for entity in entity_ids for _ in range(rows_per_entity)]}

    install_call_tool_normalizer(server)
    return server


class TestTheContract:
    def test_the_budget_grows_by_each_requested_item(self) -> None:
        assert _PER_ENTITY.budget_on("mcp", 0) == 1024
        assert _PER_ENTITY.budget_on("mcp", 5) == 1024 + 5 * 1024

    def test_the_items_are_counted_from_the_arguments(self) -> None:
        assert _PER_ENTITY.requested_items({"entity_ids": ["a", "b", "c"]}) == 3
        assert ITEM.requested_items({"entity_ids": ["a", "b", "c"]}) == 0

    def test_a_request_sized_read_says_what_it_is_sized_by(self) -> None:
        assert _PER_ENTITY.sized_by == _REASON

    def test_only_an_item_is_sized_by_the_request(self) -> None:
        with pytest.raises(ResponseContractError):
            ResponseContract("page", per_requested_item=PerRequestedItem(1024, _REASON, _named))

    def test_a_budget_per_item_needs_a_reason(self) -> None:
        with pytest.raises(ResponseContractError):
            PerRequestedItem(1024, "", _named)


class TestOnMcp:
    def test_an_answer_the_size_of_its_request_is_sent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(call_tool_normalizer, "tool_response", lambda _name: _PER_ENTITY)
        named = [f"E{index}" for index in range(12)]

        answer = answer_as_a_client(_server(rows_per_entity=1), "artifact_diagram_scaffold", entity_ids=named)

        assert len(answer["rows"]) == len(named)

    def test_an_answer_over_its_budget_per_item_is_still_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(call_tool_normalizer, "tool_response", lambda _name: _PER_ENTITY)

        answer = answer_as_a_client(
            _server(rows_per_entity=3), "artifact_diagram_scaffold", entity_ids=[f"E{i}" for i in range(12)],
        )

        assert answer["error"]["code"] == "response_too_large"
        assert answer["error"]["details"]["budget_bytes"] == 1024 + 12 * 1024


class TestTheDeclaredReads:
    def test_a_scaffold_is_budgeted_by_the_entities_named(self) -> None:
        contract = tool_response("artifact_diagram_scaffold")

        assert contract.requested_items({"entity_ids": ["a", "b"]}) == 2

    def test_an_operation_read_is_budgeted_by_the_batch_submitted(self) -> None:
        record, _ = operation_registry.begin(tool_name="artifact_bulk_write", idempotency_key=None, item_count=61)
        contract = tool_response("artifact_get_operation")

        assert contract.requested_items({"operation_id": record.operation_id}) == 61
        assert contract.requested_items({"operation_id": "op_unknown"}) == 0


def test_the_registry_records_the_size_of_the_batch_submitted() -> None:
    registry = OperationRegistry()
    record, _ = registry.begin(tool_name="artifact_bulk_delete", idempotency_key=None, item_count=7)

    assert registry.item_count(record.operation_id) == 7
    assert registry.item_count("op_unknown") == 0
