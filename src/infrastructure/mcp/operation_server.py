"""The registration point and the enforcement point shared by all four MCP mounts.

Every tool is registered with its catalog identity, and every message passes one middleware that decides
it for the principal of that message:

* `tools/call` is refused unless the principal may perform the tool's operation, and where the tool
  writes and its arguments carry a personal access token;
* `tools/list` answers with the tools the principal could call at all, so a token is never shown an
  administration tool and a read-only token is shown no write tool. Every call is still decided.

The principal is read from the HTTP request each message arrived in — the authentication layer put it
there — and bound as the acting principal while the message is handled. It is read per message, not per
session: a long-lived MCP session handles later messages in a task its first request started.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.shared.exceptions import MCPError
from mcp_types import Icon, ListToolsResult, ToolAnnotations

from src.application.access.acting import acting_as, acting_principal
from src.application.access.authorization import Decision, Denied
from src.application.identity.leaked_tokens import CREDENTIAL_IN_CONTENT, REFUSAL, carries_a_token
from src.application.operations import CATALOG
from src.application.operations.entry import Operation
from src.domain.identity.principal import Principal
from src.domain.operation_resource import Deployment, ResourceReference

#: The JSON-RPC error a refused call is answered with; `data` carries the code and reason REST carries.
ACCESS_REFUSED = -32001

_DecideFor = Callable[[Principal, Operation, Callable[[], ResourceReference]], Decision]


def _served_by(ctx: ServerRequestContext[Any, Any]) -> tuple[Principal, _DecideFor]:
    """Who this message acts as, and the decision function of the application that received it."""
    from src.infrastructure.backend.authentication import PRINCIPAL_KEY  # noqa: PLC0415
    from src.infrastructure.identity.runtime import single_user_access  # noqa: PLC0415
    from src.infrastructure.rest.dependencies import access_dependency  # noqa: PLC0415

    request = ctx.request
    if request is None:
        # No HTTP request: the server is driven in-process. It acts as whoever this unit of work acts as,
        # which in a process that serves accounts is nobody unless bound.
        return acting_principal(), single_user_access().decide
    principal = request.scope.get("state", {}).get(PRINCIPAL_KEY)
    if principal is None:
        raise MCPError(ACCESS_REFUSED, "This connection carries no credential.", {"code": "unauthenticated"})
    return principal, access_dependency(request).decide


def _refuse(decision: Denied) -> MCPError:
    return MCPError(ACCESS_REFUSED, decision.message, {"code": "forbidden", "reason_code": decision.reason})


async def enforce_tool_access(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    """The one middleware of every mount: decide a call, filter a listing, and bind the acting principal."""
    if ctx.method not in ("tools/call", "tools/list"):
        return await call_next(ctx)
    principal, decide_for = _served_by(ctx)
    if ctx.method == "tools/list":
        with acting_as(principal):
            listed = await call_next(ctx)
        if not isinstance(listed, ListToolsResult):
            return listed
        reachable = [
            tool for tool in listed.tools
            if (operation := CATALOG.by_tool.get(tool.name)) is not None
            and not isinstance(decide_for(principal, operation, Deployment), Denied)
        ]
        return listed.model_copy(update={"tools": reachable})
    params: Mapping[str, Any] = ctx.params or {}
    operation = CATALOG.by_tool.get(str(params.get("name", "")))
    if operation is None:
        # Not a tool of the catalog, so not a tool of this server: let the handler say so.
        return await call_next(ctx)
    arguments: Mapping[str, object] = params.get("arguments") or {}
    decision = decide_for(principal, operation, lambda: operation.resolve(arguments))
    if isinstance(decision, Denied):
        raise _refuse(decision)
    if operation.action != "read" and carries_a_token(arguments):
        raise MCPError(ACCESS_REFUSED, REFUSAL, {"code": CREDENTIAL_IN_CONTENT})
    with acting_as(principal):
        return await call_next(ctx)


class OperationServer(MCPServer):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.middleware.append(enforce_tool_access)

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
