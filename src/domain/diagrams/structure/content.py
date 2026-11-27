"""A diagram's own content as the structure rules see it: nodes, their connections, in stored order.

Read from the two stored blocks a diagram-owned type keeps — `diagram-entities` (one array per kind)
and `connections` (`{id, conn_type, source, target, …}`) — and written back to the same two shapes.
The pair is the one reading and the one writing of that content for the structure rules; the round
trip is held by `tests/domain/diagrams/structure/test_content_round_trip.py` over what the shape
*permits* — kinds no declaration names, fields no renderer reads, values that are not lists — since
those are exactly what a newer product may have written and an older one must not lose.

Bindings are read through `element_correspondence`, which owns them; a node's binding is the
`binding` a `Unique` facet may name.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from src.domain.diagrams.element_correspondence import element_entity_ids

_ID = "id"
_CONNECTION_TYPE = "conn_type"
_SOURCE = "source"
_TARGET = "target"
_LINK_KEYS = frozenset({_ID, _CONNECTION_TYPE, _SOURCE, _TARGET})


@dataclass(frozen=True)
class Node:
    """One diagram-owned element: its kind (the array it is stored in) and every field it states."""

    id: str
    kind: str
    fields: Mapping[str, object]

    def with_fields(self, fields: Mapping[str, object]) -> Node:
        return replace(self, fields=MappingProxyType(dict(fields)))


@dataclass(frozen=True)
class Link:
    """One diagram-local connection between two nodes, with whatever else it states."""

    id: str
    connection_type: str
    source: str
    target: str
    fields: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DiagramContent:
    """Nodes in stored order (kinds in the order the file names them), links in stored order.

    `kept` holds what `diagram-entities` carries that is not a list of records — a top-level scope
    shorthand, a kind stored in a shape this reading does not know — and `kept_connections` the
    entries of `connections` that are not a connection between two ids, so writing back loses nothing.
    """

    nodes: tuple[Node, ...] = ()
    links: tuple[Link, ...] = ()
    bindings: Mapping[str, str] = field(default_factory=dict)
    kind_order: tuple[str, ...] = ()
    kept: Mapping[str, object] = field(default_factory=dict)
    kept_connections: tuple[object, ...] = ()

    def node(self, node_id: str) -> Node | None:
        return next((node for node in self.nodes if node.id == node_id), None)

    def of_kind(self, kind: str) -> tuple[Node, ...]:
        return tuple(node for node in self.nodes if node.kind == kind)

    def link(self, link_id: str) -> Link | None:
        return next((link for link in self.links if link.id == link_id), None)

    def links_from(self, node_id: str, connection: str | None = None) -> tuple[Link, ...]:
        return tuple(
            link for link in self.links
            if link.source == node_id and (connection is None or link.connection_type == connection)
        )

    def links_to(self, node_id: str, connection: str | None = None) -> tuple[Link, ...]:
        return tuple(
            link for link in self.links
            if link.target == node_id and (connection is None or link.connection_type == connection)
        )

    def kind_of(self, node_id: str) -> str | None:
        found = self.node(node_id)
        return found.kind if found is not None else None

    def index_in_kind(self, node_id: str) -> int | None:
        found = self.node(node_id)
        if found is None:
            return None
        return next(i for i, node in enumerate(self.of_kind(found.kind)) if node.id == node_id)

    def ids(self) -> frozenset[str]:
        return frozenset(node.id for node in self.nodes) | frozenset(link.id for link in self.links)

    def with_nodes(self, nodes: Sequence[Node]) -> DiagramContent:
        order = self.kind_order + tuple(
            kind for kind in dict.fromkeys(node.kind for node in nodes) if kind not in self.kind_order
        )
        return replace(self, nodes=tuple(nodes), kind_order=order)

    def with_links(self, links: Sequence[Link]) -> DiagramContent:
        return replace(self, links=tuple(links))


def diagram_content(diagram_entities: object, connections: object, bindings: object = None) -> DiagramContent:
    """The content the two stored blocks state. Tolerant: what is not a record is kept, not refused."""
    entities = diagram_entities if isinstance(diagram_entities, Mapping) else {}
    record_kinds = {
        str(kind): records for kind, records in entities.items()
        if isinstance(records, list) and all(_is_record(record) for record in records)
    }
    nodes = tuple(
        Node(id=str(record[_ID]), kind=kind, fields=MappingProxyType(_without(record, frozenset({_ID}))))
        for kind, records in record_kinds.items() for record in records
    )
    stored_links = connections if isinstance(connections, list) else []
    return DiagramContent(
        nodes=nodes,
        links=tuple(_link(raw) for raw in stored_links if _is_link(raw)),
        kept_connections=tuple(raw for raw in stored_links if not _is_link(raw)),
        bindings=MappingProxyType(element_entity_ids(bindings)),
        kind_order=tuple(record_kinds),
        kept=MappingProxyType({str(k): v for k, v in entities.items() if str(k) not in record_kinds}),
    )


def stored_entities(content: DiagramContent) -> dict[str, object]:
    """The `diagram-entities` block `content` states — the inverse of `diagram_content`'s reading.

    A kind whose last node was removed keeps an empty array, as a stored file that never had one
    would not: the kinds the file named stay named.
    """
    arrays: dict[str, object] = {
        kind: [{_ID: node.id, **node.fields} for node in content.nodes if node.kind == kind]
        for kind in content.kind_order
    }
    return {**arrays, **content.kept}


def stored_connections(content: DiagramContent) -> list[object]:
    """The `connections` block `content` states; entries it could not read follow the links."""
    return [
        *(
            {_ID: link.id, _CONNECTION_TYPE: link.connection_type, _SOURCE: link.source, _TARGET: link.target,
             **link.fields}
            for link in content.links
        ),
        *(dict(raw) if isinstance(raw, Mapping) else raw for raw in content.kept_connections),
    ]


def _is_record(value: object) -> bool:
    return isinstance(value, Mapping) and isinstance(value.get(_ID), str | int) and bool(str(value.get(_ID)))


def _is_link(value: object) -> bool:
    return isinstance(value, Mapping) and all(
        isinstance(value.get(key), str | int) and str(value.get(key)) for key in _LINK_KEYS
    )


def _without(record: Mapping[str, object], keys: frozenset[str]) -> dict[str, object]:
    return {str(key): value for key, value in record.items() if key not in keys}


def _link(raw: Mapping[str, object]) -> Link:
    return Link(
        id=str(raw[_ID]),
        connection_type=str(raw[_CONNECTION_TYPE]),
        source=str(raw[_SOURCE]),
        target=str(raw[_TARGET]),
        fields=MappingProxyType(_without(raw, _LINK_KEYS)),
    )
