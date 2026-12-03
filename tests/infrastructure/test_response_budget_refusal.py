"""A10 — an answer over its operation's budget is a typed refusal on both surfaces, never a body.

`response_too_large` carries the budget, the size and the arguments the operation takes that narrow
it, in `NARROWING_ARGUMENTS` order — a remedy the operation does not offer is not named.

* **REST** through a FastAPI app with the budget middleware installed (`TestClient`): the shared error
  envelope, `422`, and the narrowing arguments read from the route that answered.
* **MCP** through a real client session over in-memory streams against a server carrying the shared
  `tools/call` handler — not `server.call_tool`, which bypasses the handler and with it the budget.

An answer within its budget is untouched on both; the tests prove the refusal is the budget's by
answering the same call once under a budget it fits.
"""

from __future__ import annotations

from typing import Annotated, Any

import anyio
import pytest
import yaml  # type: ignore[import-untyped]
from fastapi import Body, FastAPI, Query
from mcp import ClientSession
from mcp.server.lowlevel.server import ServerRequestContext
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.shared.memory import create_client_server_memory_streams
from mcp.types import CallToolRequestParams, TextContent
from starlette.testclient import TestClient

from src.application.response_contract import BudgetOverride, ResponseContract
from src.infrastructure.backend import response_size
from src.infrastructure.backend.response_size import ResponseBudget
from src.infrastructure.mcp import call_tool_normalizer
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.rest.contracts.error_responses import install_error_contracts
from src.infrastructure.rest.route_policy import BY_OPERATION, RouteRow

#: A page-class read the manifest declares, served by the test app at its own path.
_NODES = BY_OPERATION["assurance_list_nodes"]
_ROWS = [{"node_id": f"N-{index}", "name": "a node with a name long enough to count"} for index in range(40)]


def _tight(budget: int) -> ResponseContract:
    return ResponseContract("page", BudgetOverride(budget, "a budget chosen by the test to refuse or admit"))


# ── REST ──────────────────────────────────────────────────────────────────────


def _rest(monkeypatch: pytest.MonkeyPatch, budget: int) -> TestClient:
    row = RouteRow("GET", _NODES.template, "collection", _NODES.operation_id, "typed", response=_tight(budget))
    monkeypatch.setattr(response_size, "row_for_request", lambda _method, _path: row)
    app = FastAPI()
    install_error_contracts(app)

    @app.get(_NODES.template)
    def nodes(
        limit: Annotated[int | None, Query()] = None, cursor: Annotated[str | None, Query()] = None,
    ) -> dict[str, Any]:
        return {"items": _ROWS, "next_cursor": None, "total": len(_ROWS)}

    app.add_middleware(ResponseBudget)
    return TestClient(app)


class TestRest:
    @pytest.mark.verifies("REQ@1796315253.JvFm5gD")
    def test_over_budget_is_the_envelope_naming_what_narrows_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        answered = _rest(monkeypatch, 512).get(_NODES.template)

        assert answered.status_code == 422
        detail = answered.json()["detail"]
        assert detail["code"] == "response_too_large"
        assert detail["details"]["budget_bytes"] == 512
        assert detail["details"]["response_bytes"] > 512
        # The route takes `limit` and `cursor`; only `limit` narrows, and nothing it lacks is named.
        assert detail["details"]["narrow_by"] == ["limit"]
        assert detail["request_id"]
        assert "N-0" not in answered.text

    def test_a_narrowing_argument_read_from_the_body_is_named_too(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A POST read takes its `limit` in the body (viewpoint execution); the refusal names it."""
        row = RouteRow("POST", "/execute", "operation", _NODES.operation_id, "typed", response=_tight(512))
        monkeypatch.setattr(response_size, "row_for_request", lambda _method, _path: row)
        app = FastAPI()
        install_error_contracts(app)

        @app.post("/execute")
        def execute(
            slug: Annotated[str | None, Body()] = None, limit: Annotated[int | None, Body()] = None,
        ) -> dict[str, Any]:
            return {"entities": _ROWS}

        app.add_middleware(ResponseBudget)
        answered = TestClient(app).post("/execute", json={"slug": "x"})

        assert answered.status_code == 422
        assert answered.json()["detail"]["details"]["narrow_by"] == ["limit"]

    def test_within_budget_the_answer_is_sent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        answered = _rest(monkeypatch, 64 * 1024).get(_NODES.template)

        assert answered.status_code == 200
        assert len(answered.json()["items"]) == len(_ROWS)


# ── MCP ───────────────────────────────────────────────────────────────────────


def _mcp() -> MCPServer:
    server = MCPServer(name="budget-probe")

    @server.tool(name="assurance_list_nodes", structured_output=True)
    def nodes(
        limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    ) -> dict[str, object]:
        return {"items": _ROWS, "next_cursor": None, "total": len(_ROWS)}

    install_call_tool_normalizer(server)
    return server


def _call(server: MCPServer) -> Any:
    answered: dict[str, Any] = {}

    async def session() -> None:
        lowlevel = server._lowlevel_server
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            async with anyio.create_task_group() as group:
                group.start_soon(
                    lambda: lowlevel.run(
                        server_streams[0], server_streams[1], lowlevel.create_initialization_options(),
                    ),
                )
                async with ClientSession(client_streams[0], client_streams[1]) as client:
                    await client.initialize()
                    answered["result"] = await client.call_tool("assurance_list_nodes", {})
                group.cancel_scope.cancel()

    anyio.run(session)
    return answered["result"]


class TestMcp:
    @pytest.mark.verifies("REQ@1796315253.JvFm5gD")
    def test_over_budget_is_refused_in_band_naming_what_narrows_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(call_tool_normalizer, "tool_response", lambda _name: _tight(512))

        result = _call(_mcp())

        assert result.is_error
        refused = yaml.safe_load(next(block.text for block in result.content if isinstance(block, TextContent)))
        error = refused["error"]
        assert error["code"] == "response_too_large"
        assert error["path"] == "limit"
        assert error["details"]["budget_bytes"] == 512
        assert error["details"]["response_bytes"] > 512
        assert error["details"]["narrow_by"] == ["limit", "fields"]
        assert result.structured_content is None

    def test_within_budget_the_answer_is_sent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(call_tool_normalizer, "tool_response", lambda _name: _tight(256 * 1024))

        result = _call(_mcp())

        assert not result.is_error
        assert len(result.structured_content["items"]) == len(_ROWS)


class TestAWritesReceipt:
    def test_is_never_refused_however_large(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The write has happened; refusing its receipt would hide that it did."""
        server = MCPServer(name="receipt-probe")

        @server.tool(name="artifact_bulk_write")
        def write(detail: str = "full") -> dict[str, object]:
            return {"committed": True, "items": _ROWS}

        install_call_tool_normalizer(server)
        monkeypatch.setattr(call_tool_normalizer, "tool_response", lambda _name: _tight(512))

        entry = server._lowlevel_server.get_request_handler("tools/call")
        params = CallToolRequestParams(name="artifact_bulk_write", arguments={})
        context = ServerRequestContext(
            session=None, lifespan_context=None, protocol_version=None,
            method="tools/call", params=params, request_id=1,
        )
        result = anyio.run(entry.handler, context, params)

        assert not result.is_error
        assert yaml.safe_load(result.content[0].text)["committed"] is True


class TestAStreamIsNeverHeld:
    def test_the_event_stream_passes_through_while_it_never_ends(self) -> None:
        """A budget is checked over a whole body, so a body that never ends must never be held for one:
        `/api/events` by its manifest row (a stream, unbudgeted) and by its content type alike. The
        stream here never ends; the first event must still leave, within a timeout."""
        import asyncio

        sent: list[dict[str, Any]] = []
        first_event = asyncio.Event()

        async def endless(scope: Any, receive: Any, send: Any) -> None:
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"text/event-stream")]})
            while True:
                await send({"type": "http.response.body", "body": b"data: tick\n\n", "more_body": True})
                await asyncio.sleep(0.01)

        async def outer_send(message: Any) -> None:
            sent.append(dict(message))
            if message["type"] == "http.response.body":
                first_event.set()

        async def nothing() -> dict[str, Any]:
            await asyncio.sleep(3600)
            return {"type": "http.disconnect"}

        async def open_and_wait() -> None:
            scope = {"type": "http", "method": "GET", "path": "/api/events", "headers": []}
            streaming = asyncio.ensure_future(ResponseBudget(endless)(scope, nothing, outer_send))
            try:
                await asyncio.wait_for(first_event.wait(), timeout=5)
            finally:
                streaming.cancel()

        asyncio.run(open_and_wait())

        assert sent[0]["type"] == "http.response.start"
        assert any(message["type"] == "http.response.body" for message in sent)


class TestAReadBoundedBySettings:
    def test_its_refusal_names_the_settings_to_lower(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A viewpoint execution is bounded by two configured limits; a deployment that raises them past
        what the budget holds is told which settings to lower, not only that the answer was too large."""
        served = BY_OPERATION["viewpoints_execute_viewpoint"].response_contract
        assert served is not None and served.remedy is not None
        tight = ResponseContract(
            "item", BudgetOverride(512, "a budget the test sets below the answer"), remedy=served.remedy,
        )
        row = RouteRow("POST", "/execute", "operation", "viewpoints_execute_viewpoint", "typed", response=tight)
        monkeypatch.setattr(response_size, "row_for_request", lambda _method, _path: row)
        app = FastAPI()
        install_error_contracts(app)

        @app.post("/execute")
        def execute(limit: Annotated[int | None, Body(embed=True)] = None) -> dict[str, Any]:
            return {"entities": _ROWS}

        app.add_middleware(ResponseBudget)
        message = TestClient(app).post("/execute", json={}).json()["detail"]["message"]

        assert "viewpoints.execution_max_entities" in message
        assert "viewpoints.execution_max_connections" in message
        assert "limit" in message
