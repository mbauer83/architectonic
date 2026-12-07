"""How paths and query parameters resolve on the REST surface.

Both are *behavioural* decisions, so the tests assert the outcome rather than the mechanism:
Starlette resolves by declaration order and Vue Router by specificity, and a test that asserted
either mechanism would break on an upgrade that preserved the behaviour.

**An incomplete detail path is not a collection.** ``/api/entities/`` is a detail path whose
identifier is missing, and Starlette's default is to redirect it to ``/api/entities`` — quietly
answering a different question than the one asked. A client that built that URL has a bug, and the
redirect hides it until something depends on the wrong answer.

**A repeated scalar query parameter is a contradiction, not a preference.** ``?id=a&id=b`` asks for
two things through a parameter that names one, and both Starlette and FastAPI silently take the
last. That is the worst available answer: the caller's first value is discarded with no signal, so a
GUI that accumulated a stale parameter shows data for an artifact the user is not looking at.

**An undeclared query parameter is invalid on a manifest operation.** The GUI transport sends
only operation parameters, so there are no globally accepted query keys.
"""

from __future__ import annotations

from typing import cast

from fastapi import Request
from fastapi._compat import field_annotation_is_sequence
from fastapi.dependencies.models import Dependant
from fastapi.dependencies.utils import _get_flat_fields_from_params, get_validation_alias
from fastapi.routing import APIRoute, _get_scope_effective_route_context

from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.route_policy import BY_KEY


def _query_parameters(dependant: Dependant) -> dict[str, bool]:
    """The accepted wire names and whether each takes multiple values."""
    # FastAPI resolves union and generic annotations here as well as plain types.
    parameters = {
        get_validation_alias(field): field_annotation_is_sequence(
            cast("type[object] | None", field.field_info.annotation)
        )
        for field in _get_flat_fields_from_params(dependant.query_params)
    }
    for dependency in dependant.dependencies:
        parameters.update(_query_parameters(dependency))
    return parameters


async def validate_query_parameters(request: Request) -> None:
    """Check the matched operation against FastAPI's query declarations, including dependencies."""
    if not request.query_params:
        return
    route = request.scope.get("route")
    if not isinstance(route, APIRoute):
        return
    context = _get_scope_effective_route_context(request.scope)
    dependant = route.dependant if context is None else context.dependant
    parameters = _query_parameters(dependant)
    unknown = sorted(request.query_params.keys() - parameters.keys())
    template = route.path if context is None else context.path
    if unknown and (request.method, template) in BY_KEY:
        names = ", ".join(repr(name) for name in unknown)
        allowed = ", ".join(sorted(parameters)) or "no query parameters"
        raise ApiError(
            422,
            "validation_error",
            f"Unknown query parameter(s): {names}. This operation accepts {allowed}.",
            ValidationErrorDetails(field_errors=[
                FieldError(field=f"query.{name}", message=f"Expected one of: {allowed}.")
                for name in unknown
            ]),
        )
    repeated = sorted(
        name for name, sequence in parameters.items()
        if not sequence and len(request.query_params.getlist(name)) > 1
    )
    if repeated:
        raise ApiError(
            422,
            "validation_error",
            "A single-valued query parameter was supplied more than once.",
            ValidationErrorDetails(
                field_errors=[
                    FieldError(field=f"query.{name}", message="expected exactly one value")
                    for name in repeated
                ]
            ),
        )
