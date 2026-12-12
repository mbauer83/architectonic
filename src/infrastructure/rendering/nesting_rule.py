"""Which of a picture's relations are drawn by nesting: the one question, asked of the one owner.

`ConnectionTypeInfo.drawn_nested` answers it for a relation type between two element types — the `nesting`
class (composition, aggregation) and the pairs the ontology's `nested_relationships` names (a host's
assignment of an artifact). A renderer, a reconcile or a reader of a drawn body asks it of a connection
through `nesting_of`, which knows the ends' types; none of them reads the classes itself.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from src.domain.artifact_id import stable_id
from src.domain.modules.module_types import ConnectionTypeName
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo

#: Whether a connection is drawn by nesting its target inside its source.
Nests = Callable[[ConnectionRecord], bool]

NESTING = ("nesting",)


def nesting_of(
    connection_type: Callable[[ConnectionTypeName], ConnectionTypeInfo | None],
    entities: Iterable[EntityRecord],
    nesting_classes: Iterable[str] = NESTING,
) -> Nests:
    """The nesting answer for connections among *entities*, by *connection_type*'s declaration."""
    type_of = {stable_id(entity.artifact_id): entity.artifact_type for entity in entities}
    classes = tuple(nesting_classes)

    def nests(conn: ConnectionRecord) -> bool:
        info = connection_type(ConnectionTypeName(conn.conn_type))
        return info is not None and info.drawn_nested(
            type_of.get(stable_id(conn.source)), type_of.get(stable_id(conn.target)), classes,
        )

    return nests


def nesting_classes_of(config: Mapping[str, object]) -> tuple[str, ...]:
    """The classes a diagram type nests by: its `layout.nesting_connection_classes`, `nesting` unless stated."""
    layout = config.get("layout", {})
    values: object = layout.get("nesting_connection_classes", list(NESTING)) if isinstance(layout, Mapping) else []
    return tuple(str(value) for value in values) if isinstance(values, list) else ()
