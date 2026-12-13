"""The three exception handlers and the request-id middleware that make the envelope real.

Three, not one. A single catch-all would leave the 114 existing ``HTTPException`` raise sites
returning ``{"detail": "<a sentence>"}``, so the typed envelope would describe a minority of the
error responses this surface actually produces — a published contract that is false for most of
its own surface is worse than none.

* ``RequestValidationError`` — FastAPI's own 422, with the field errors moved under ``details``.
* ``HTTPException`` — every raise site, mapped to the envelope with its status preserved.
* anything else — a generic 500 whose body never contains the exception's text.

One more is specific rather than generic: an operation the remote refused for want of a credential
(`GitCredentialsRequired`) answers `git_credentials_required` wherever it arises.

Every error response carries ``Cache-Control: no-store``. That is required on the assurance
surface, where a cached or revalidatable error would let a reader distinguish an above-ceiling
id from an absent one, and it is correct everywhere else too: an error body is a statement about
one moment.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.routing import Match, Route

from src.application.artifacts.write_effects import OutsideYourScope
from src.infrastructure.git.credential_refusal import GitCredentialsRequired
from src.infrastructure.git.enterprise_branch_lifecycle import EnterpriseNotARepository
from src.infrastructure.git.held_credentials import CleartextRemoteRefused
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    DenialDetails,
    ErrorBody,
    ErrorCode,
    ErrorEnvelope,
    FieldError,
    GitCredentialsRequiredDetails,
    ValidationErrorDetails,
    status_error_code,
)
from src.infrastructure.rest.routers._served import without_server_locations

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"

_NO_STORE_HEADERS = {"Cache-Control": "no-store"}

#: Denial codes the write gate treats as retryable, so a client can tell "try again" from "no".
_RETRYABLE_STATUS = 423


def request_id_of(request: Request) -> str:
    """The current request's id, or a fresh one if the middleware did not run.

    Never absent: the id is the only handle a user has on a failure that produced no other
    output, so an error response without one is an error report nobody can follow up.
    """
    existing = getattr(request.state, "request_id", None)
    return str(existing) if existing else uuid.uuid4().hex


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Any]]
) -> Any:
    """Attach an id to the request and echo it on the response.

    Emitted in the envelope *and* as a header so it is quotable whether the caller reads the body
    (a client) or the exchange (a proxy log, a browser network panel).
    """
    request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


def _envelope(
    status_code: int, body: ErrorBody, *, request_id: str, extra: dict[str, str] | None = None
) -> JSONResponse:
    """The envelope, with the headers every error carries — and the refusal's own beneath them.

    ``extra`` goes first so ``no-store`` and the request id cannot be overridden by a caller: the
    confidentiality contract is not a refusal's to relax.

    The message names no place on the server's disk (P2 item 15). Many raise sites hand on an exception's
    own sentence — git's words, a write-path refusal naming the repository it looked in — and this is the
    one place every one of them passes.
    """
    told = body.model_copy(update={"message": without_server_locations(body.message)})
    return JSONResponse(
        status_code=status_code,
        content=ErrorEnvelope(detail=told).model_dump(mode="json"),
        headers={**(extra or {}), **_NO_STORE_HEADERS, REQUEST_ID_HEADER: request_id},
    )


def api_error_response(exc: ApiError, *, request_id: str) -> JSONResponse:
    """*exc* as the envelope — for a refusal made before the application runs, where no handler can."""
    body = ErrorBody(code=exc.code, message=exc.message, details=exc.details, request_id=request_id)
    return _envelope(exc.status_code, body, request_id=request_id, extra=exc.headers)


async def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """A raise that had something specific to say. Its details are already validated."""
    assert isinstance(exc, ApiError)
    return api_error_response(exc, request_id=request_id_of(request))


#: The status a refusal for want of a git credential answers with. A conflict with the process's
#: state rather than an authentication failure of this request: the request was understood and the
#: caller is allowed to make it; the backend lacks what the remote asks for.
GIT_CREDENTIALS_REQUIRED_STATUS = 409


def git_credentials_error(exc: GitCredentialsRequired) -> ApiError:
    """`exc` as the typed refusal: protocol, remote and whether a held credential was refused, and how a
    caller of this surface supplies it."""
    return ApiError(
        GIT_CREDENTIALS_REQUIRED_STATUS,
        "git_credentials_required",
        f"{exc} Enter it when the GUI asks, or set {exc.environment_hint} and restart the backend.",
        GitCredentialsRequiredDetails(protocol=exc.protocol, remote=exc.remote_url, rejected=exc.rejected),
    )


async def git_credentials_required_handler(request: Request, exc: Exception) -> JSONResponse:
    """A git operation the remote refused for want of a credential, wherever in a handler it arose.

    Installed for the exception type rather than caught per route, so every operation that pushes,
    fetches or lists the remote answers the same refusal. It is not a `RuntimeError`, so a route that
    reports other failures of the same operation as its own 500 does not catch it.
    """
    assert isinstance(exc, GitCredentialsRequired)
    return api_error_response(git_credentials_error(exc), request_id=request_id_of(request))


async def cleartext_remote_handler(request: Request, exc: Exception) -> JSONResponse:
    """A remote over plain http that was not contacted while a credential is held: nothing to retry until
    the remote is changed, so a `conflict` with the reason."""
    return api_error_response(ApiError(409, "conflict", str(exc)), request_id=request_id_of(request))


async def enterprise_not_a_repository_handler(request: Request, exc: Exception) -> JSONResponse:
    """Work bound for the enterprise repository's working branch, where that repository is no git repository:
    a `conflict` with the deployment's state, saying what to do, wherever in a handler it arose."""
    return api_error_response(ApiError(409, "conflict", str(exc)), request_id=request_id_of(request))


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """FastAPI's 422. The field errors move under ``details`` rather than replacing the envelope.

    ``loc`` is joined with dots into a path a client can address: ``body.definition.slug`` says
    which input to highlight, where FastAPI's list of mixed strings and indices does not.
    """
    assert isinstance(exc, RequestValidationError)
    request_id = request_id_of(request)
    field_errors = [
        FieldError(
            field=".".join(str(part) for part in error.get("loc", ())),
            message=str(error.get("msg", "invalid")),
        )
        for error in exc.errors()
    ]
    return _envelope(
        422,
        ErrorBody(
            code="validation_error",
            message="The request did not match the expected shape.",
            details=ValidationErrorDetails(field_errors=field_errors),
            request_id=request_id,
        ),
        request_id=request_id,
    )


def _detail_message(detail: object) -> str:
    """A raise site's ``detail`` rendered as prose, whatever shape it arrived in."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        message = detail.get("message") or detail.get("detail")
        if isinstance(message, str):
            return message
    return str(detail)


def _allowed_methods(request: Request) -> set[str]:
    """Collect matching methods, giving a literal address priority over an identity template."""
    literal: set[str] = set()
    parameterized: set[str] = set()
    for route in iter_route_contexts(request.app.routes):
        if not isinstance(route.original_route, Route) or not route.methods:
            continue
        match, _ = route.matches(request.scope)
        if match is not Match.NONE:
            methods = parameterized if route.param_convertors else literal
            methods.update(route.methods)
    return literal or parameterized


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Every ``HTTPException`` raise site, mapped into the envelope with its status kept.

    The status carries the code, because that is what the raise site actually decided. A 423 is
    additionally marked retryable: the write gate's whole point is that the caller should try
    again, and a client cannot infer that from a sentence.
    """
    assert isinstance(exc, StarletteHTTPException | HTTPException)
    request_id = request_id_of(request)
    code: ErrorCode = status_error_code(exc.status_code)
    message = _detail_message(exc.detail)
    details = (
        DenialDetails(reason_code=code, retryable=exc.status_code == _RETRYABLE_STATUS)
        if code in ("forbidden", "write_rejected")
        else None
    )
    headers = dict(exc.headers or {})
    if exc.status_code == 405:
        # Starlette's first partial match supplies only that route's methods.
        allowed = _allowed_methods(request)
        if allowed:
            headers = {key: value for key, value in headers.items() if key.lower() != "allow"}
            headers["Allow"] = ", ".join(sorted(allowed))
    return _envelope(
        exc.status_code,
        ErrorBody(code=code, message=message, details=details, request_id=request_id),
        request_id=request_id,
        extra=headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """A failure nobody anticipated. Logged in full, disclosed as nothing.

    The exception's text is never in the body: it is the one place where a stack-trace fragment,
    a file path or a fragment of confidential content would be handed to whoever asked.
    """
    request_id = request_id_of(request)
    logger.exception(
        "Unhandled exception request_id=%s method=%s path=%s",
        request_id, request.method, request.url.path,
    )
    return _envelope(
        500,
        ErrorBody(
            code="internal_error",
            message="The request could not be completed.",
            request_id=request_id,
        ),
        request_id=request_id,
    )


async def outside_your_scope_handler(request: Request, exc: Exception) -> JSONResponse:
    """A write whose effects reach content its writer may not write: refused as a decision, with its code."""
    assert isinstance(exc, OutsideYourScope)
    request_id = request_id_of(request)
    details = DenialDetails(reason_code=exc.code)
    return _envelope(
        403, ErrorBody(code="forbidden", message=str(exc), details=details, request_id=request_id),
        request_id=request_id,
    )


def install_error_contracts(app: FastAPI) -> None:
    """Register the request-id middleware and all three handlers on the application."""
    app.middleware("http")(request_id_middleware)
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(OutsideYourScope, outside_your_scope_handler)
    app.add_exception_handler(GitCredentialsRequired, git_credentials_required_handler)
    app.add_exception_handler(CleartextRemoteRefused, cleartext_remote_handler)
    app.add_exception_handler(EnterpriseNotARepository, enterprise_not_a_repository_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
