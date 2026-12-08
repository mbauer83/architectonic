"""One failure vocabulary across both surfaces, in each surface's own shape.

MCP is JSON-RPC and has no HTTP envelope, so it answers in band: ``{"error": {code, path, message}}``
rather than ``{"detail": {code, message, details, request_id}}``. The *shape* genuinely cannot be
shared. The **codes** can, and until now were not — MCP answered ``execution-timeout``,
``derivation-limit`` and ``binding-cardinality-violation`` for failures REST reports as
``traversal_time_budget_exceeded`` and ``binding_cardinality_violation``, so an agent reading both
surfaces saw two names for one thing. That is the defect 0.2.0 spent itself removing, left standing
on the one surface the HTTP work never touched.

The codes here are members of the REST surface's ``ErrorCode``, and ``test_mcp_error_vocabulary``
holds them to it. Importing the alias is deliberate: a second list would be a second vocabulary
again, one commit later.

``path`` has no REST counterpart — the envelope carries ``details.field_errors[].field`` instead —
and is kept because it is what an MCP client has to locate the offending input with.
"""

from __future__ import annotations

from typing import NotRequired, TypedDict

from src.application.viewpoints.parameter_binding import ViewpointParameterError
from src.domain.viewpoints.viewpoint_binding_evaluation import BindingCardinalityError
from src.infrastructure.git.credential_refusal import GitCredentialsRequired
from src.infrastructure.mcp.refusal_details import NotConfiguredDetails, RefusalDetails
from src.infrastructure.rest.contracts.errors import ErrorCode
from src.infrastructure.rest.routers._served import without_server_locations


class InBandError(TypedDict):
    """MCP's error shape: no envelope, so the failure travels as the result.

    Constructed as a ``TypedDict`` and returned inside a ``dict[str, object]`` — the tools' own
    return type, which is invariant. The declaration still does its work where it matters: the code
    and the two strings are checked at the point each constructor builds one.

    ``details`` is absent unless the code declares one, mirroring REST's ``ERROR_DETAIL_TYPES``,
    where a code with nothing structured to add carries ``None`` rather than an empty object.
    """

    code: ErrorCode
    path: str
    message: str
    details: NotRequired[RefusalDetails]


def failure(
    code: ErrorCode,
    path: str,
    message: str,
    details: RefusalDetails | None = None,
) -> dict[str, object]:
    """Build the one answer shape every MCP refusal uses.

    Public because the assurance refusals are constructed in their own module — the vocabulary is
    shared, the list of refusals is not, and putting all of both here would make one file carry two
    surfaces' worth of reasons. Every refusal on every mount funnels through this function, which is
    what lets ``test_mcp_error_vocabulary`` check the shape once rather than per call site — and what lets
    the message name no place on the server's disk (P2 item 15), as REST's envelope does.
    """
    error = InBandError(code=code, path=path, message=without_server_locations(message))
    if details is not None:
        error["details"] = details
    return {"error": error}


def _error(code: ErrorCode, path: str, message: str) -> dict[str, object]:
    return failure(code, path, message)


def rejected_parameter(exc: ViewpointParameterError) -> dict[str, object]:
    """A parameter the query does not declare, declares as required, or types differently.

    ``validation_error``, as REST reports it, with the parameter in ``path`` — the machine-readable
    part, in the field a client reads it from. The message is a sentence about the *expectation* the
    value failed (``"anchor: expected entity-id, got boolean"``); it used to be the exception's own
    finer code followed by the parameter name, which put a word this release retired into prose on
    both surfaces and said nothing a caller could act on.
    """
    return _error("validation_error", f"parameters/{exc.parameter}", str(exc))


def rejected_input(message: str, *, path: str = "query") -> dict[str, object]:
    """A malformed query or presentation payload."""
    return _error("validation_error", path, message)


def binding_cardinality(exc: BindingCardinalityError) -> dict[str, object]:
    """A binding that resolved to the wrong number of items."""
    return _error("binding_cardinality_violation", "query", str(exc))


def traversal_budget_exceeded(message: str, *, path: str = "query") -> dict[str, object]:
    """The traversal ran out of time or of relationships.

    One code for both, as on the REST surface: the caller's remedy is the same — narrow the query —
    and which bound was reached first is not a distinction they act on differently.
    """
    return _error("traversal_time_budget_exceeded", path, message)


def not_configured(capability: str, remedy: str, message: str) -> dict[str, object]:
    """The deployment lacks what the tool needs: a statement about the server, not the call, answered as REST
    answers it, with the capability and the operator's remedy."""
    return failure("not_configured", "deployment", message, NotConfiguredDetails(capability=capability, remedy=remedy))


def git_credentials_refusal(exc: GitCredentialsRequired) -> str:
    """A remote's refusal for want of a git credential, as an MCP caller is told it: the refusal, and why
    the remedy is not a tool. An agent session would have to carry the secret in its context and transcript
    to pass it on, so there is deliberately no tool that accepts one."""
    return (
        f"{exc} Secrets are not accepted over MCP: have the person enter it when the GUI asks, or set "
        f"{exc.environment_hint} and restart the backend."
    )
