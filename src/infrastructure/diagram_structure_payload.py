"""One diagram type's declared structure as a plain payload — what REST and MCP serve the canvas and agents.

The domain's facets, arrangements and deletion rules are frozen dataclasses; each is served as its fields, tagged
with its class name in kebab case (`EndBound` is `{"facet": "end-bound", ...}`). One writing for both surfaces:
`GET /api/diagram-types/{type}/structure` (whose closed response model `rest/contracts/diagram_structure.py`
builds from the same dataclasses) and the `structure` block of `artifact_authoring_guidance` for a diagram type.
The rendering options a type offers are served in the same document, since a client building a diagram's
controls asks the type once.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from typing import cast

from src.domain.diagrams.rendering_options import RenderingOption
from src.domain.diagrams.structure.declaration import StructureDeclaration


def tag_of(value_type: type) -> str:
    """A domain value's wire name: its class name in kebab case."""
    return re.sub(r"(?<!^)(?=[A-Z])", "-", value_type.__name__).lower()


def _plain(value: object, tag_key: str | None = None) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        stated = {item.name: _plain(getattr(value, item.name)) for item in fields(value)}
        return {tag_key: tag_of(type(value)), **stated} if tag_key is not None else stated
    if isinstance(value, frozenset | set):
        return sorted((_plain(item) for item in value), key=repr)
    if isinstance(value, tuple | list):
        return [_plain(item) for item in value]
    if isinstance(value, dict) or hasattr(value, "items"):
        return {str(key): _plain(item) for key, item in cast(dict[object, object], value).items()}
    return value


def structure_payload(
    diagram_type: str, declaration: StructureDeclaration, rendering_options: Sequence[RenderingOption] = (),
) -> dict[str, object]:
    """`declaration`, and the rendering options the type offers beside it, as `DiagramStructureResponse` reads them."""
    return {
        "diagram_type": diagram_type,
        "arrangement": _plain(declaration.arrangement, "arrangement") if declaration.arrangement else None,
        "kinds": sorted(declaration.kinds),
        "connection_types": sorted(declaration.connection_types),
        "facets": [_plain(facet, "facet") for facet in declaration.facets],
        "on_target_delete": {name: _plain(rule, "deletion") for name, rule in declaration.on_target_delete.items()},
        "on_delete": dict(declaration.on_delete),
        "rendering_options": [_plain(option) for option in rendering_options],
    }
