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
from dataclasses import fields, is_dataclass
from functools import cache, reduce
from types import UnionType
from typing import Annotated, Any, Literal, TypeAliasType, Union, cast, get_args, get_origin, get_type_hints

from pydantic import (
    BaseModel,
    Field,
    GetJsonSchemaHandler,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    create_model,
    model_serializer,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from src.domain.diagrams.rendering_options import RenderingOption
from src.domain.diagrams.structure.declaration import (
    BandedFlow,
    Bridge,
    Cascade,
    Detach,
    Free,
    NodeDeletion,
    Ordinal,
    RefuseWhileConnected,
)
from src.domain.diagrams.structure.facets import Facet
from src.infrastructure.diagram_structure_payload import structure_payload, tag_of
from src.infrastructure.rest.contracts.wire_shape import Closed

__all__ = ["DiagramStructureResponse", "structure_payload", "tag_of"]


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
RenderingOptionResponse = _model_of(RenderingOption, None)


class DiagramStructureResponse(Closed):
    """Every rule one diagram type declares about its own content, as the domain evaluates them.

    `facets` in the order the evaluator walks them; `on_target_delete` keyed by connection type and
    `on_delete` by kind, for those the type states (a connection not listed detaches; a kind not listed
    is deleted without asking). Empty throughout for a type that declares no structure. `rendering_options` are
    the ways a diagram of the type may be drawn differently, which a diagram chooses under `rendering-options`.
    """

    diagram_type: str
    arrangement: ArrangementResponse | None  # type: ignore[valid-type]
    kinds: list[str]
    connection_types: list[str]
    facets: list[FacetResponse]  # type: ignore[valid-type]
    on_target_delete: dict[str, TargetDeletionResponse]  # type: ignore[valid-type]
    on_delete: dict[str, NodeDeletion]
    #: The ways a diagram of the type may be drawn differently, each with its values and default.
    rendering_options: list[RenderingOptionResponse]  # type: ignore[valid-type]

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler,
    ) -> JsonSchemaValue:
        """The fields' own schema: the serializer below changes which nulls survive, never the shape."""
        return handler(cast(CoreSchema, {key: value for key, value in core_schema.items() if key != "serialization"}))

    @model_serializer(mode="wrap")
    def _every_rule_stated(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> Any:
        """Written whole even where a route omits nulls: in a structure a null is a statement — `role: null` is a
        bound that places nothing, `maximum: null` one without an upper limit — so the guidance route, which
        omits its own unset fields, serves the same document `GET /api/diagram-types/{t}/structure` does."""
        return _stated(self) if info.exclude_none else handler(self)


def _stated(value: object) -> object:
    """*value* as JSON, every field included: the structure's own serialisation, `exclude_none` ignored."""
    if isinstance(value, BaseModel):
        return {name: _stated(getattr(value, name)) for name in type(value).model_fields}
    if isinstance(value, list | tuple):
        return [_stated(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _stated(item) for key, item in value.items()}
    return value
