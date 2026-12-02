"""A neighbourhood walked over a reader's adjacency: the walk the stores make, for a reader that names its own nodes.

The index walks its own table of relations (a recursive query per tier), by the ids the relations are stored with.
A reader of the model names a promoted element by its original id wherever its engagement holds a proxy for it
(`artifact_index.element_view`), so its walk has to step from an element to what is related to it in either tier —
including at an element it only passes through. The walk is the stores' walk over the adjacency the caller states:
every simple path counts, and an entity is listed at each distance it is reached by.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from src.domain.artifact_id import canonical_entity_key
from src.domain.ontology_representation.artifact_types import ConnectionRecord

Adjacency = Callable[[str], Iterable[str]]


def neighbours_by_distance(start: str, max_hops: int, adjacent: Adjacency) -> dict[str, set[str]]:
    """The entities within *max_hops* of *start*, by distance, over *adjacent*; *start* itself, in either id form,
    is not its own neighbour."""
    own = canonical_entity_key(start)
    result: dict[str, set[str]] = {}
    frontier: list[tuple[str, frozenset[str]]] = [(start, frozenset({own}))]
    for depth in range(1, max_hops + 1):
        reached: list[tuple[str, frozenset[str]]] = []
        for at, visited in frontier:
            for neighbour in adjacent(at):
                key = canonical_entity_key(neighbour)
                if key not in visited:
                    result.setdefault(str(depth), set()).add(neighbour)
                    reached.append((neighbour, visited | {key}))
        frontier = reached
    return result


def element_adjacency(
    connections: Iterable[ConnectionRecord], named: Mapping[str, str], conn_type: str | None,
) -> dict[str, set[str]]:
    """Each end of *connections* (of *conn_type*, where one is named) to the ends it is related to, every end named
    as *named* names it — a proxy as the element it stands for (`proxied_targets`)."""
    edges: dict[str, set[str]] = {}
    for record in connections:
        if conn_type is not None and record.conn_type != conn_type:
            continue
        source, target = named.get(record.source, record.source), named.get(record.target, record.target)
        edges.setdefault(source, set()).add(target)
        edges.setdefault(target, set()).add(source)
    return edges
