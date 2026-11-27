"""The response contract for one diagram type's declared structure — the rules the canvas evaluates offers from.

Derived from the domain's own values rather than restated: every facet, arrangement and deletion
behaviour in `src.domain.diagrams.structure` is a frozen dataclass, and the closed model each is served
as is built from its fields here, tagged with its name (`EndBound` is `{"facet": "end-bound", …}`). A
facet added to the domain is served without a second declaration of it, and a field renamed there is
renamed on the wire, which `contracts:check` then reports to the client — the drift a hand-kept mirror of
twenty facets would hide.
"""

from __future__ import annotations

import operator
import re
from dataclasses import fields, is_dataclass
from functools import cache, reduce
from types import UnionType
from typing import Annotated, Any, Literal, TypeAliasType, Union, cast, get_args, get_origin, get_type_hints

from pydantic import Field, create_model

from src.domain.diagrams.structure.declaration import (
    BandedFlow,
    Bridge,
    Cascade,
    Detach,
    Free,
    NodeDeletion,
    Ordinal,
    RefuseWhileConnected,
    StructureDeclaration,
)
from src.domain.diagrams.structure.facets import Facet
from src.infrastructure.rest.contracts.wire_shape import Closed


def tag_of(value_type: type) -> str:
    """A domain value's wire name: its class name in kebab case."""
    return re.sub(r"(?<!^)(?=[A-Z])", "-", value_type.__name__).lower()


def _wire_type(hint: object) -> object:
    if isinstance(hint, TypeAliasType):
        return _wire_type(hint.__value__)
    if isinstance(hint, type) and is_dataclass(hint):
        return _model_of(hint, None)
    origin, arguments = get_origin(hint), get_args(hint)
    if origin in (Union, UnionType):
        return _union(tuple(_wire_type(argument) for argument in arguments))
    if origin is tuple and len(arguments) == 2 and arguments[1] is Ellipsis or origin in (frozenset, set, list):
        return list.__class_getitem__(_wire_type(arguments[0]))
    if origin is tuple:
        return tuple.__class_getitem__(tuple(_wire_type(argument) for argument in arguments))
    if origin is not None and getattr(origin, "__name__", "") == "Mapping":
        return dict.__class_getitem__((_wire_type(arguments[0]), _wire_type(arguments[1])))
    return hint


@cache
def _model_of(value_type: type, tag_key: str | None) -> type[Closed]:
    """The closed model a domain dataclass is served as; tagged under `tag_key` when one is given."""
    hints = get_type_hints(value_type)
    declared: dict[str, Any] = {item.name: (_wire_type(hints[item.name]), ...) for item in fields(value_type)}
    if tag_key is not None:
        # A type built at run time from a value: the checker cannot read it, pydantic does.
        declared = {tag_key: (Literal[tag_of(value_type)], ...), **declared}  # type: ignore[valid-type]
    return cast(type[Closed], create_model(f"{value_type.__name__}Structure", __base__=Closed, **declared))


def _union(members: tuple[object, ...]) -> object:
    """The union of types built at run time."""
    return reduce(operator.or_, members)


def _tagged(members: tuple[type, ...], tag_key: str) -> object:
    models = _union(tuple(_model_of(member, tag_key) for member in members))
    return Annotated[models, Field(discriminator=tag_key)]  # type: ignore[valid-type]


_FACETS = cast(tuple[type, ...], get_args(Facet.__value__))
FacetResponse = _tagged(_FACETS, "facet")
ArrangementResponse = _tagged((Free, Ordinal, BandedFlow), "arrangement")
TargetDeletionResponse = _tagged((Cascade, Detach, RefuseWhileConnected, Bridge), "deletion")


class DiagramStructureResponse(Closed):
    """Every rule one diagram type declares about its own content, as the domain evaluates them.

    `facets` in the order the evaluator walks them; `on_target_delete` keyed by connection type and
    `on_delete` by kind, for those the type states (a connection not listed detaches; a kind not listed
    is deleted without asking). Empty throughout for a type that declares no structure.
    """

    diagram_type: str
    arrangement: ArrangementResponse | None  # type: ignore[valid-type]
    kinds: list[str]
    connection_types: list[str]
    facets: list[FacetResponse]  # type: ignore[valid-type]
    on_target_delete: dict[str, TargetDeletionResponse]  # type: ignore[valid-type]
    on_delete: dict[str, NodeDeletion]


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


def structure_payload(diagram_type: str, declaration: StructureDeclaration) -> dict[str, object]:
    """`declaration` as `DiagramStructureResponse` reads it."""
    return {
        "diagram_type": diagram_type,
        "arrangement": _plain(declaration.arrangement, "arrangement") if declaration.arrangement else None,
        "kinds": sorted(declaration.kinds),
        "connection_types": sorted(declaration.connection_types),
        "facets": [_plain(facet, "facet") for facet in declaration.facets],
        "on_target_delete": {name: _plain(rule, "deletion") for name, rule in declaration.on_target_delete.items()},
        "on_delete": dict(declaration.on_delete),
    }
