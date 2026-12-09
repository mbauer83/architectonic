import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import yaml  # type: ignore[import-untyped]
from mcp.server.lowlevel.server import ServerRequestContext
from mcp.server.mcpserver import Context, MCPServer  # type: ignore[import-not-found]
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolRequestParams, CallToolResult, TextContent

from src.application.artifacts.write_effects import OutsideYourScope
from src.application.mutation_authorization import MutationRejected
from src.application.repository_confinement import LocationRefused
from src.application.response_contract import ResponseTooLarge, observe_response_size, too_large
from src.application.response_shaping import omit_nulls
from src.infrastructure.diagram_body_ownership import BodyWrittenByHand
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.mcp.location_parameters import confined_arguments
from src.infrastructure.mcp.read_tool_responses import is_read_tool, tool_response
from src.infrastructure.mcp.refusal_details import DrawnByHandDetails, ResponseTooLargeDetails
from src.infrastructure.mcp.retired_argument_names import ConflictingArgumentNames, current_argument_names
from src.infrastructure.rest.routers._served import without_server_locations

logger = logging.getLogger(__name__)


def _dump_yaml_text(data: object) -> str:
    dumped = yaml.dump(
        data,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    )
    if not isinstance(dumped, str):
        raise TypeError("yaml.dump returned non-string output")
    return dumped.rstrip()


def _reject_unknown_parameters(tool: Any, arguments: dict[str, Any]) -> None:
    """Fail loud on an unknown tool parameter instead of silently dropping it.

    MCPServer's argument model ignores extra fields (pydantic ``extra='ignore'``) and this
    handler dispatches with ``validate_input=False``, so without this check a mistyped or
    unrecognized parameter is silently discarded and the tool runs with its defaults — an easy
    way to get a confidently wrong result (e.g. a filter typo returning the full, unfiltered
    payload). The check is skipped for tools whose input schema explicitly opts into
    ``additionalProperties`` (e.g. a ``**kwargs`` signature). The raised message enumerates the
    accepted parameters with their descriptions so the caller can correct the call immediately;
    the low-level server converts it into an ``isError`` tool result.
    """
    schema = getattr(tool, "parameters", None)
    if not isinstance(schema, dict) or schema.get("additionalProperties", False):
        return
    properties = schema.get("properties")
    properties = properties if isinstance(properties, dict) else {}
    accepted = set(properties)
    context_kwarg = getattr(tool, "context_kwarg", None)
    if isinstance(context_kwarg, str):
        accepted.add(context_kwarg)
    unknown = [key for key in arguments if key not in accepted]
    if not unknown:
        return
    listed = []
    for pname in sorted(properties):
        spec: dict[str, Any] = properties[pname] if isinstance(properties[pname], dict) else {}
        detail = spec.get("description") or spec.get("title") or ""
        ptype = spec.get("type", "")
        head = f"  - {pname}" + (f" ({ptype})" if ptype else "")
        listed.append(head + (f": {detail}" if detail else ""))
    accepted_block = "\n".join(listed) if listed else "  (this tool takes no parameters)"
    raise ToolError(
        f"Unknown parameter(s) {sorted(unknown)} for tool {tool.name!r}. "
        f"Accepted parameters:\n{accepted_block}"
    )


def _current_names(tool: Any, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """`arguments` under the names the tool takes now (`retired_argument_names`)."""
    try:
        return current_argument_names(tool_name, arguments, _parameter_names(tool))
    except ConflictingArgumentNames as conflict:
        raise ToolError(str(conflict)) from conflict


def normalize_incoming_tool_name(tool_name: str, *, known_tools: set[str]) -> str:
    """Normalize an incoming tool name from bridges that namespace tools."""

    if tool_name in known_tools:
        return tool_name

    for sep in ("-", ":", ".", "/"):
        if sep in tool_name:
            candidate = tool_name.rsplit(sep, 1)[-1]
            if candidate in known_tools:
                return candidate
    return tool_name


def install_call_tool_normalizer(mcp: MCPServer) -> None:
    """Replace the server's `tools/call` handler with one that normalizes, refuses and answers in YAML.

    Three things the default handler does not do, each of which has its own reason:

    * **Normalize the incoming tool name.** A bridge that namespaces its tools sends
      `server:artifact_verify`; the tool is registered as `artifact_verify`.
    * **Accept a retired argument name** under the name the tool takes now (`mode` and `return_mode`
      are `detail`), for one release, before any parameter is checked.
    * **Refuse an unknown parameter.** The argument model ignores extra fields, so without this a
      mistyped filter is silently dropped and the tool runs with its defaults — a confidently wrong
      answer rather than an error.
    * **Answer in compact YAML.** The content block is what a model reads, and YAML of the same data
      is materially fewer tokens than JSON. Structured content keeps the tool's data, because that
      is what the output schema describes.
    * **Omit nulls**, from both halves. A null is a field the record does not have, and stating that
      on every row of a list is bytes nobody learns from. Two nulls are kept because they are
      statements: a page's `next_cursor` (null says "the last page", and the page contract has it
      on every page), and a key the output schema requires.
    * **Hold the answer to its budget**: measured against the tool's response class
      (`read_tool_responses`), over both halves as sent, and refused as `response_too_large` —
      naming the arguments this tool takes that narrow it — when a read is over. A transport that
      carries the answer anyway fails on its own event limit with nothing a caller can act on. A
      write's receipt is measured and never refused: the write has already happened.

    Registered through `Server.add_request_handler`, which is the sanctioned replacement in `mcp` 2.x
    for the `@server.call_tool()` decorator this used to reach for. The handler mirrors the SDK's own
    `_handle_call_tool`: it builds the same `Context` and returns a `CallToolResult`.
    """

    async def _call_tool_handler(
        ctx: ServerRequestContext[Any], params: CallToolRequestParams
    ) -> CallToolResult:
        try:
            return _within_budget(mcp, await _answer(ctx, params))
        except MCPError:
            raise
        except LocationRefused as refused:
            logger.info("Tool %r refused a location: %r", params.name, str(refused))
            return _told(str(refused))
        except ToolError as failed:
            if isinstance(by_hand := failed.__cause__, BodyWrittenByHand):
                logger.info("Tool %r refused the call: %r", params.name, str(by_hand))
                return refused_in_band(_drawn_by_hand(by_hand))
            refusal = _refusal_in(failed)
            if refusal is None:
                logger.exception("Tool %r raised an unexpected exception", params.name)
                refusal = str(failed)
            else:
                # %r keeps caller-supplied text on one line.
                logger.info("Tool %r refused the call: %r", params.name, refusal)
            return _told(refusal)
        except Exception:
            logger.exception("Tool %r raised an unexpected exception", params.name)
            return _told(f"Error executing tool {params.name}: the call could not be completed.")

    async def _answer(ctx: ServerRequestContext[Any], params: CallToolRequestParams) -> _Answered:
        known = {tool.name for tool in mcp._tool_manager.list_tools()}  # type: ignore[attr-defined]
        normalized = normalize_incoming_tool_name(params.name, known_tools=known)
        return _Answered(normalized, params.arguments or {}, await _dispatched(ctx, params, normalized))

    async def _dispatched(
        ctx: ServerRequestContext[Any], params: CallToolRequestParams, normalized: str
    ) -> CallToolResult:
        if normalized != params.name:
            logger.info("Normalized incoming tool name %r -> %r", params.name, normalized)

        tool = mcp._tool_manager.get_tool(normalized)  # type: ignore[attr-defined]
        named = _current_names(tool, normalized, params.arguments or {})
        if tool is not None:
            _reject_unknown_parameters(tool, named)
        # Every location a client names is confined to the configured repositories before any tool
        # sees it — the one place all four servers' calls pass (`location_parameters`).
        arguments = confined_arguments(normalized, named)

        context: Context[Any, Any] = Context(
            request_context=ctx,
            mcp_server=mcp,
            input_params=params,
            subscriptions=mcp._subscriptions,  # type: ignore[attr-defined]
        )
        if tool is not None and tool.fn_metadata.output_schema is not None:
            # A structured tool: let the SDK build the result, then re-render its readable half from
            # the structured half. The two must describe the same data, and the structured half is
            # what the output schema promises, so it is the one to render *from*.
            answered = await mcp._tool_manager.call_tool(  # type: ignore[attr-defined]
                normalized, arguments, context, convert_result=True
            )
            kept = _stated_nulls(normalized, tool.fn_metadata.output_schema)
            return _rendered_as_yaml(answered, _without_nulls(answered.structured_content, kept))

        # An unstructured tool: take what the function returned, before the SDK turns a mapping into
        # a JSON blob. Rendering that blob would mean reading back a syntax just written, and what
        # came out of doing so was the JSON quoted inside a YAML string.
        returned = await mcp._tool_manager.call_tool(  # type: ignore[attr-defined]
            normalized, arguments, context, convert_result=False
        )
        if isinstance(returned, (dict, list)):
            pruned = _without_nulls(returned, _stated_nulls(normalized, None))
            return CallToolResult(content=[TextContent(type="text", text=_dump_yaml_text(pruned))])
        if tool is None:
            return CallToolResult(content=[TextContent(type="text", text=str(returned))])
        converted = tool.fn_metadata.convert_result(returned)
        if isinstance(converted, CallToolResult):
            return converted
        raise TypeError(f"tool {normalized!r} converted its result to {type(converted).__name__}")

    mcp._lowlevel_server.add_request_handler(  # type: ignore[attr-defined]
        "tools/call", CallToolRequestParams, _call_tool_handler
    )


@dataclass(frozen=True, slots=True)
class _Answered:
    """One call's answer, with what was asked: the tool and the arguments, which may size its budget."""

    name: str
    arguments: Mapping[str, object]
    result: CallToolResult


def _within_budget(mcp: MCPServer, answered: _Answered) -> CallToolResult:
    """The answer, measured against its tool's budget as it is sent — both halves of the result, the
    YAML text and the structured content, because both travel in one event — or the refusal it earns.
    A refusal is not an answer the budget describes and is not measured. A read sized by the request
    is budgeted for the items its arguments ask for (`ResponseContract.per_requested_item`)."""
    name, result = answered.name, answered.result
    if result.is_error:
        return result
    sent = len(result.model_dump_json(by_alias=True, exclude_none=True).encode())
    contract = tool_response(name)
    measured = observe_response_size(name, "mcp", contract, sent, contract.requested_items(answered.arguments))
    if not is_read_tool(name):
        # A write's receipt is measured and never refused: the write has happened, and refusing its
        # receipt would hide that it did.
        return result
    tool = mcp._tool_manager.get_tool(name)  # type: ignore[attr-defined]
    refusal = too_large(measured, _parameter_names(tool), contract)
    return result if refusal is None else _refused_as_too_large(refusal)


def _parameter_names(tool: Any) -> frozenset[str]:
    schema = getattr(tool, "parameters", None)
    properties = schema.get("properties") if isinstance(schema, dict) else None
    return frozenset(properties) if isinstance(properties, dict) else frozenset()


def _refused_as_too_large(refusal: ResponseTooLarge) -> CallToolResult:
    """`response_too_large` in band, as every MCP refusal is shaped (`execution_failure.failure`)."""
    details = ResponseTooLargeDetails(
        budget_bytes=refusal.budget, response_bytes=refusal.size, narrow_by=list(refusal.narrow_by),
    )
    return refused_in_band(failure("response_too_large", next(iter(refusal.narrow_by), ""), refusal.message, details))


def _drawn_by_hand(refused: BodyWrittenByHand) -> dict[str, object]:
    """The refusal of a write that would regenerate a picture drawn by hand, under the code and with the
    constructs REST answers it with: the sentence unchanged, and what the hand drew as data."""
    details = DrawnByHandDetails(
        field=refused.field, manual_layout=refused.why.manual_layout,
        hand_drawn=refused.why.to_mapping(),  # type: ignore[typeddict-item]
    )
    return failure("drawn_by_hand", refused.field, str(refused), details)


def _told(failed: str) -> CallToolResult:
    """A failed call's sentence as its caller is told it: with no place on the server's disk in it (P2 item 15),
    as REST's error envelope tells its message. A crash's own text is not told at all: it is logged."""
    return CallToolResult(content=[TextContent(type="text", text=without_server_locations(failed))], is_error=True)


def refused_in_band(refused: dict[str, object]) -> CallToolResult:
    """A refusal built by `execution_failure.failure` as the error result a `tools/call` answers, in YAML."""
    return CallToolResult(content=[TextContent(type="text", text=_dump_yaml_text(refused))], is_error=True)


def _refusal_in(failed: ToolError) -> str | None:
    """The sentence a failed call owes its caller, or None when the failure was a crash.

    The write path refuses with ``ValueError`` — a sentence naming what was wrong and the operation
    that does what the caller wanted — and the authorization policy with ``MutationRejected``; REST
    translates both at its routes. `mcp` 2.x wraps
    anything that is not a ``ToolError`` as ``UnexpectedToolError``, whose message is only "Error
    executing tool <name>", so without this translation every such refusal reached an MCP caller as
    a crash with its reason removed. This is the one MCP boundary, so the translation is made here
    rather than by teaching the write path the MCP vocabulary.
    """
    if not isinstance(failed, UnexpectedToolError):
        return str(failed)
    cause = failed.__cause__
    refusal = ValueError | MutationRejected | OutsideYourScope
    return str(cause) if isinstance(cause, refusal) and str(cause) else None


def _stated_nulls(tool_name: str, output_schema: dict[str, Any] | None) -> frozenset[str]:
    """The top-level keys whose null is a statement, not an absence: a page's end, a required key."""
    page_end = {"next_cursor"} if tool_response(tool_name).response_class == "page" else set()
    required: list[object] = (output_schema or {}).get("required") or []
    return frozenset({*page_end, *(str(key) for key in required)})


def _without_nulls(data: Any, kept: frozenset[str]) -> Any:
    """`data` without its nulls, except the top-level keys in `kept`, which stay where they were."""
    pruned = omit_nulls(data)
    if not isinstance(data, dict) or not isinstance(pruned, dict):
        return pruned
    return {key: pruned.get(key) for key in data if key in pruned or key in kept}


def _rendered_as_yaml(result: CallToolResult, data: object | None) -> CallToolResult:
    """Replace a result's readable content with YAML of `data`, keeping everything else as it is.

    An error result is passed through untouched: its content is a sentence written for a reader, and
    YAML of a sentence is the same sentence with quotes around it.
    """
    if result.is_error or data is None:
        return result
    return result.model_copy(update={
        "content": [TextContent(type="text", text=_dump_yaml_text(data))],
        "structured_content": data,
    })
