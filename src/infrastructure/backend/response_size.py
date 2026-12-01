"""Hold each REST answer to the budget its operation declares, and say how large it was.

The budget is the route-policy row's response contract (`RouteRow.response_contract`), found by the
one matcher every row-keyed middleware uses (`row_for_request`). This layer logs the size — every
answer at DEBUG, one over its budget at WARNING — and answers `X-Response-Bytes`. An answer over its
budget is not sent: it is refused with the shared error envelope, `422 response_too_large`, carrying
the budget, the size and the arguments the operation takes that narrow it (`too_large`). A body
nobody can use is worse than a refusal that says how to ask for less, and the GUI's reads that are
legitimately large carry a budget override on their row, with its reason.

What it leaves alone, and why each matters:

* **Anything but a success.** A refusal — the authorizer's, a 404, a validation error — is answered as
  it was decided and is not a response the operation's budget describes. This is also what keeps the
  layer from ever acting on an operation the authorizer has not admitted: it measures only bodies the
  route produced, after every decision about the request was made.
* **An event stream.** Its body never ends, and the connection's own layer closes it when the
  credential behind it ends; holding its chunks to count them would hold the stream. Recognised by
  its content type, whatever its row says.
* **What no row budgets.** A path no operation claims (the MCP mounts, the GUI's files, `/health`), a
  stream row, and an export, which is media and unbudgeted on REST, pass straight through unbuffered.

A budgeted answer is held until its last chunk so the header can carry the size: these are JSON bodies
the route has already built whole, so holding them costs nothing they did not already cost.

**Placement.** Innermost of the application's middleware, so it measures what the route answered,
before the conditional-read layer turns a match into a 304 and inside every layer that may refuse a
request on its own — authentication included, wherever it is installed.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from fastapi.dependencies.models import Dependant
from fastapi.dependencies.utils import get_flat_params
from fastapi.routing import APIRoute

from src.application.response_contract import ResponseTooLarge, observe_response_size, too_large
from src.infrastructure.rest.contracts.error_responses import api_error_response
from src.infrastructure.rest.contracts.errors import ApiError, ResponseTooLargeDetails
from src.infrastructure.rest.route_policy import row_for_request

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

#: The header an answer's measured size travels in.
RESPONSE_BYTES_HEADER = "x-response-bytes"

_EVENT_STREAM = b"text/event-stream"


def _content_type(start: Message) -> bytes:
    return next((value for name, value in start.get("headers", []) if name.lower() == b"content-type"), b"")


def _is_measured(start: Message) -> bool:
    status = int(start.get("status", 0))
    return 200 <= status < 300 and not _content_type(start).startswith(_EVENT_STREAM)


def _body_parameters(dependant: Dependant) -> list[str]:
    """The body fields a route reads, its sub-dependencies' included."""
    return [
        *(field.alias for field in dependant.body_params),
        *(name for sub in dependant.dependencies for name in _body_parameters(sub)),
    ]


def _parameters(scope: Scope) -> frozenset[str]:
    """The parameters of the route that answered — query, path and body — as routing left it in the scope."""
    route = scope.get("route")
    if not isinstance(route, APIRoute):
        return frozenset()
    return frozenset(
        [*(parameter.alias for parameter in get_flat_params(route.dependant)), *_body_parameters(route.dependant)]
    )


def _request_id(scope: Scope) -> str:
    state: MutableMapping[str, Any] = scope.get("state") or {}
    return str(state.get("request_id") or uuid.uuid4().hex)


async def _refuse(scope: Scope, send: Send, refusal: ResponseTooLarge) -> None:
    error = ApiError(
        422, "response_too_large", refusal.message,
        ResponseTooLargeDetails(
            budget_bytes=refusal.budget, response_bytes=refusal.size, narrow_by=list(refusal.narrow_by),
        ),
    )

    async def nothing_more() -> Message:
        return {"type": "http.disconnect"}

    await api_error_response(error, request_id=_request_id(scope))(scope, nothing_more, send)


class ResponseBudget:
    """ASGI middleware holding each budgeted success body to its operation's budget."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        row = row_for_request(scope["method"], scope["path"]) if scope["type"] == "http" else None
        contract = row.response_contract if row is not None else None
        if row is None or contract is None or contract.budget_on("rest") is None:
            await self.app(scope, receive, send)
            return

        held_start: Message | None = None
        chunks: list[bytes] = []
        passing_through = False

        async def measured(message: Message) -> None:
            nonlocal held_start, passing_through
            if passing_through:
                await send(message)
                return
            if message["type"] == "http.response.start":
                if not _is_measured(message):
                    passing_through = True
                    await send(message)
                    return
                held_start = message
                return
            if message["type"] != "http.response.body" or held_start is None:
                await send(message)
                return
            chunks.append(bytes(message.get("body", b"")))
            if message.get("more_body", False):
                return
            body = b"".join(chunks)
            measured = observe_response_size(row.operation_id, "rest", contract, len(body))
            refusal = too_large(measured, _parameters(scope), contract)
            if refusal is not None:
                await _refuse(scope, send, refusal)
                return
            headers = [
                (name, value) for name, value in held_start.get("headers", [])
                if name.lower() != RESPONSE_BYTES_HEADER.encode()
            ]
            headers.append((RESPONSE_BYTES_HEADER.encode(), str(len(body)).encode()))
            await send({**held_start, "headers": headers})
            await send({"type": "http.response.body", "body": body, "more_body": False})

        await self.app(scope, receive, measured)
