"""Operation ids for the generated OpenAPI document, taken from the route-policy manifest.

FastAPI's default id is the handler's function name with the path mangled onto it —
``read_entity_api_entity_get``. Two things are wrong with that for a published contract. It leaks
an implementation detail (rename the function, break the client), and it *contains the path*, so
every route this migration renames would rename its operation id too. Since the TypeScript
generator keys its output by operation id, that would rewrite the whole generated surface for a
change that is not supposed to alter a single payload.

So the id comes from the manifest, where it is declared as ``{tag}_{verb}_{resource}`` and is
stable across the rename: a legacy address and its canonical replacement resolve to the *same*
operation id, which is what lets the generated types stay still while the routes move.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.infrastructure.rest.route_policy import BY_KEY

if TYPE_CHECKING:
    from fastapi import FastAPI
    from fastapi.routing import APIRoute


def manifest_operation_id(route: "APIRoute") -> str:
    """Require a cataloged route for every published operation."""
    if not route.include_in_schema:
        from fastapi.routing import generate_unique_id  # noqa: PLC0415

        return generate_unique_id(route)
    methods = route.methods or set()
    if len(methods) != 1:
        raise ValueError(f"Expected one method for {route.path}, got {methods!r}")
    return BY_KEY[(next(iter(methods)), route.path)].operation.operation_id


def verify_registered_operations(app: FastAPI) -> None:
    """Explicit FastAPI operation ids bypass its id generator; check those mounts too."""
    from fastapi.routing import APIRoute, iter_route_contexts  # noqa: PLC0415

    seen: set[str] = set()
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute) or route.path is None:
            continue
        if not route.include_in_schema and not route.path.startswith(("/api/", "/admin/api/")):
            continue
        for method in route.methods or ():
            operation = BY_KEY[(method, route.path)].operation
            if route.unique_id != operation.operation_id or operation.operation_id in seen:
                raise ValueError(f"Invalid operation registration for {method} {route.path}: {route.unique_id!r}")
            seen.add(operation.operation_id)
