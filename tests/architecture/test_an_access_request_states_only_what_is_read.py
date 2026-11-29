"""A request body of the access area refuses a field it does not declare.

**What this stops.** Every request body of the area — an account change, a new token, a role in a list
of changes — accepted fields it had no use for and answered as if it had understood them.
`{"sytem_administrator": false}` sent to an account changed nothing and was answered 200; a holder who
sent their own `email` to the route that changes their name was answered 200 with the name changed and
the address not. These are the requests that decide who may do what, and a misspelt field in one is a
mistake only the server can see.

**How it is held.** By the served document, so a body added later is held too: every operation of the
area that takes a JSON body names a component that says `additionalProperties: false`, and so does
every component such a body is made of.

**What it does not cover.** The rest of the API. The count of open request bodies outside the area is
printed by the last test for whoever takes that up; it is not asserted, because closing them is a
change to what those routes accept that nobody has decided.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from src.infrastructure.backend.arch_backend_app import _build_app


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    return dict(_build_app().openapi())


def _bodies(document: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Each operation that takes a JSON body, with the schema of that body."""
    for item in document["paths"].values():
        for operation in item.values():
            if not isinstance(operation, dict) or "operationId" not in operation:
                continue
            content = (operation.get("requestBody") or {}).get("content") or {}
            schema = (content.get("application/json") or {}).get("schema")
            if schema is not None:
                yield operation["operationId"], schema


def _open_objects(schema: dict[str, Any], components: dict[str, Any], seen: set[str]) -> Iterator[str]:
    """The names of the object components reachable from `schema` that admit undeclared fields."""
    if ref := schema.get("$ref"):
        name = ref.rsplit("/", 1)[1]
        if name in seen:
            return
        seen.add(name)
        component = components[name]
        if component.get("type") == "object" and component.get("additionalProperties") is not False:
            yield name
        yield from _open_objects(component, components, seen)
        return
    for key in ("anyOf", "oneOf", "allOf"):
        for part in schema.get(key) or ():
            yield from _open_objects(part, components, seen)
    if isinstance(items := schema.get("items"), dict):
        yield from _open_objects(items, components, seen)
    for part in (schema.get("properties") or {}).values():
        if isinstance(part, dict):
            yield from _open_objects(part, components, seen)


def test_every_request_body_of_the_access_area_is_closed(document: dict[str, Any]) -> None:
    components = document["components"]["schemas"]
    asked = {name: schema for name, schema in _bodies(document) if name.startswith("access_")}
    assert len(asked) >= 15, "the area's writes take bodies"

    open_ones = {
        operation: sorted(_open_objects(schema, components, set())) for operation, schema in asked.items()
    }

    assert {operation: names for operation, names in open_ones.items() if names} == {}


def test_the_walk_sees_an_open_body(document: dict[str, Any]) -> None:
    """Something outside the area is still open, or this walk could not tell."""
    components = document["components"]["schemas"]
    elsewhere = {
        operation for operation, schema in _bodies(document)
        if not operation.startswith("access_") and list(_open_objects(schema, components, set()))
    }

    print(f"operations outside the access area with an open request body: {len(elsewhere)}")
    assert elsewhere, "if every body of the API is closed, hold all of them here and drop this test"
