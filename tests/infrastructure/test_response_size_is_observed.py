"""Each answer is measured against its operation's budget where every answer already passes.

REST: `ResponseBudget`, keyed by the route-policy row. MCP: the shared `tools/call` handler,
over both halves of a tool result. Both log every measurement at DEBUG and an over-budget one at
WARNING. An answer within its budget is unchanged but for the `X-Response-Bytes` header; one over it
is refused, and `test_response_budget_refusal.py` holds how.

The placement constraints are tested rather than trusted: a refusal is not measured (so the layer
never acts on a request no one admitted), an event stream is never held, and the layer is the
innermost of the application's middleware, inside every layer that may refuse a request on its own.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from mcp.server.lowlevel.server import ServerRequestContext
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.types import CallToolRequestParams
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from src.application.response_contract import CATALOG, BudgetOverride, ResponseContract
from src.infrastructure.backend import response_size
from src.infrastructure.backend.response_size import RESPONSE_BYTES_HEADER, ResponseBudget
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.rest.route_policy import BY_OPERATION, RouteRow

_LOGGER = "arch.response_budget"
#: A catalog the manifest declares, at the path the test app serves it on.
_STATS = BY_OPERATION["taxonomy_read_repository_stats"]


def _app(*routes: Route) -> TestClient:
    application = Starlette(routes=list(routes))
    application.add_middleware(ResponseBudget)
    return TestClient(application)


def _stats(_request: Any) -> Response:
    return JSONResponse({"entities": 3, "connections": 1})


def _sizes(caplog: pytest.LogCaptureFixture) -> list[Any]:
    return [record.response_size for record in caplog.records if record.name == _LOGGER]


class TestARestAnswer:
    def test_a_budgeted_success_says_how_large_it_is(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG, logger=_LOGGER):
            answered = _app(Route(_STATS.template, _stats)).get(_STATS.template)

        assert answered.status_code == 200
        assert answered.headers[RESPONSE_BYTES_HEADER] == str(len(answered.content))
        [measured] = _sizes(caplog)
        assert (measured.operation, measured.surface, measured.response_class) == (
            "taxonomy_read_repository_stats", "rest", "catalog",
        )
        assert measured.size == len(answered.content)

    def test_over_budget_is_a_warning_and_the_answer_is_refused(
        self, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Measured first, so an operator sees it; then refused, so no caller receives it
        (`test_response_budget_refusal.py` holds the refusal's shape)."""
        tight = ResponseContract("catalog", BudgetOverride(4, "a budget no answer fits, to observe one over it"))
        row = RouteRow(
            "GET", _STATS.template, "catalog", "taxonomy_read_repository_stats", "typed", response=tight,
        )
        monkeypatch.setattr(response_size, "row_for_request", lambda _method, _path: row)
        with caplog.at_level(logging.DEBUG, logger=_LOGGER):
            answered = _app(Route(_STATS.template, _stats)).get(_STATS.template)

        assert answered.status_code == 422
        assert answered.json()["detail"]["code"] == "response_too_large"
        assert [record.levelno for record in caplog.records if record.name == _LOGGER] == [logging.WARNING]

    def test_a_refusal_is_answered_as_decided_and_not_measured(self, caplog: pytest.LogCaptureFixture) -> None:
        """What the authorizer refuses never reaches a budget: only bodies the route produced are."""
        def refused(_request: Any) -> Response:
            return JSONResponse({"error": {"code": "forbidden"}}, status_code=403)

        with caplog.at_level(logging.DEBUG, logger=_LOGGER):
            answered = _app(Route(_STATS.template, refused)).get(_STATS.template)

        assert answered.status_code == 403
        assert RESPONSE_BYTES_HEADER not in answered.headers
        assert _sizes(caplog) == []

    def test_a_path_no_operation_claims_passes_untouched(self) -> None:
        answered = _app(Route("/health", _stats)).get("/health")

        assert RESPONSE_BYTES_HEADER not in answered.headers

    def test_an_export_is_not_held(self) -> None:
        image = BY_OPERATION["icons_read_icon_image"]
        assert image.response_contract is not None
        assert image.response_contract.budget_on("rest") is None

        answered = _app(Route(image.template, lambda _r: Response(b"\x89PNG", media_type="image/png"))).get(
            "/api/icons/ICN@1.a/image",
        )
        assert RESPONSE_BYTES_HEADER not in answered.headers


class TestAnEventStream:
    def test_its_first_event_leaves_before_the_stream_ends(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Even under a row that budgets it: the content type decides, so nothing is held."""
        row = RouteRow("GET", _STATS.template, "catalog", "taxonomy_read_repository_stats", "typed", response=CATALOG)
        monkeypatch.setattr(response_size, "row_for_request", lambda _method, _path: row)
        sent: list[dict[str, Any]] = []
        release = asyncio.Event()

        async def stream(scope: Any, receive: Any, send: Any) -> None:
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"text/event-stream")]})
            await send({"type": "http.response.body", "body": b"data: one\n\n", "more_body": True})
            await release.wait()
            await send({"type": "http.response.body", "body": b"", "more_body": False})

        async def outer_send(message: Any) -> None:
            sent.append(dict(message))
            if message["type"] == "http.response.body" and message.get("more_body"):
                release.set()

        async def nothing() -> dict[str, Any]:
            return {"type": "http.disconnect"}

        observer = ResponseBudget(stream)
        scope = {"type": "http", "method": "GET", "path": _STATS.template, "headers": []}
        asyncio.run(asyncio.wait_for(observer(scope, nothing, outer_send), timeout=5))

        assert [message["type"] for message in sent] == [
            "http.response.start", "http.response.body", "http.response.body",
        ]
        assert RESPONSE_BYTES_HEADER.encode() not in dict(sent[0]["headers"])

    def test_a_streaming_success_of_another_type_is_still_measured(self) -> None:
        def chunks(_request: Any) -> StreamingResponse:
            return StreamingResponse(iter([b'{"a":', b"1}"]), media_type="application/json")

        answered = _app(Route(_STATS.template, chunks)).get(_STATS.template)

        assert answered.headers[RESPONSE_BYTES_HEADER] == "7"


class TestThePlacement:
    def test_it_is_the_innermost_of_the_applications_middleware(self) -> None:
        """Inside every layer that may refuse a request on its own — CORS, the body limit, the error
        envelope, and authentication wherever it is installed — and inside the conditional read, so it
        measures what the route answered rather than a 304."""
        from src.infrastructure.backend.arch_backend_app import _build_app

        stack = [entry.cls for entry in _build_app().user_middleware]

        assert stack[-1] is ResponseBudget, [getattr(cls, "__name__", repr(cls)) for cls in stack]
        assert stack.count(ResponseBudget) == 1


class TestAnMcpAnswer:
    def _invoke(self, server: MCPServer, name: str) -> Any:
        entry = server._lowlevel_server.get_request_handler("tools/call")
        params = CallToolRequestParams(name=name, arguments={})
        context = ServerRequestContext(
            session=None, lifespan_context=None, protocol_version=None,
            method="tools/call", params=params, request_id=1,
        )
        return asyncio.run(entry.handler(context, params))

    def test_both_halves_are_counted_under_the_tools_own_class(self, caplog: pytest.LogCaptureFixture) -> None:
        server = MCPServer(name="probe")

        @server.tool(name="artifact_query_stats", structured_output=True)
        def stats() -> dict[str, int]:
            return {"entities": 3}

        install_call_tool_normalizer(server)
        with caplog.at_level(logging.DEBUG, logger=_LOGGER):
            answered = self._invoke(server, "artifact_query_stats")

        [measured] = _sizes(caplog)
        assert (measured.operation, measured.surface, measured.response_class) == (
            "artifact_query_stats", "mcp", "catalog",
        )
        assert measured.size == len(answered.model_dump_json(by_alias=True, exclude_none=True).encode())
        assert answered.structured_content == {"entities": 3}

    def test_a_refusal_is_not_measured(self, caplog: pytest.LogCaptureFixture) -> None:
        server = MCPServer(name="probe")

        @server.tool(name="artifact_query_stats")
        def stats() -> dict[str, int]:
            raise ValueError("refused")

        install_call_tool_normalizer(server)
        with caplog.at_level(logging.DEBUG, logger=_LOGGER):
            answered = self._invoke(server, "artifact_query_stats")

        assert answered.is_error
        assert _sizes(caplog) == []
