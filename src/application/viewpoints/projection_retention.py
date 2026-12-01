"""Which of a viewpoint's population an answer carries: the retention rule, stated once.

An execution keeps at most `limit` entities — primary members before expanded context, each in id
order, so context neighbours drop first — and, of the connections whose both ends it kept, at most
`connection_limit`: modelled before derived, each in id order. The entity limit alone bounded
nothing where a viewpoint derives relationships, because the connections between the kept entities
grow with their square. The styled
projection the GUI paints an execution with answers for the same items. It used to answer for the
whole population, which grows with the repository: 6.9 MB on this repository's own model, for a view
that draws a few hundred of them. Both answers now read the one rule here, so the projection styles
exactly what the execution returned and says how much more there was.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace

from src.application.viewpoints.ports import RepositoryReadAccess
from src.domain.viewpoints.viewpoint_projection import ProjectedOccurrence, ViewpointProjection

#: The connection limit of a use that answers no one — a derivation reading an execution to decide
#: what a generated diagram holds. A response's limit bounds what is sent; it must not silently cut
#: what an internal decision is made from.
EVERY_CONNECTION = sys.maxsize


def entity_limit(requested: int | None, *, default: int, maximum: int) -> int:
    """The limit an answer applies — of entities, or of connections: what was asked for, or
    `default`, never above `maximum`."""
    return max(0, min(requested if requested is not None else default, maximum))


def retention_order(projection: ViewpointProjection) -> tuple[list[str], list[str]]:
    """The population's primary and expanded entity ids, each in id order."""
    def members(membership: str) -> list[str]:
        return sorted(
            item.item_id for item in projection.items
            if item.item_kind == "entity" and item.membership == membership
        )

    return members("primary"), members("expanded")


def retained_entity_ids(projection: ViewpointProjection, limit: int) -> frozenset[str]:
    """The entities an answer bounded by `limit` keeps: primary before expanded, so context drops first."""
    primary, expanded = retention_order(projection)
    return frozenset((primary + expanded)[:limit])


def connection_ends(item: ProjectedOccurrence, read_access: RepositoryReadAccess) -> tuple[str, str] | None:
    """A connection occurrence's two ends, as the repository states them where it holds the connection."""
    connection = read_access.get_connection(item.item_id)
    source = connection.source if connection is not None else item.source_id
    target = connection.target if connection is not None else item.target_id
    return None if source is None or target is None else (source, target)


def retained_connection_ids(
    projection: ViewpointProjection, kept: frozenset[str], connection_limit: int, read_access: RepositoryReadAccess,
) -> frozenset[str]:
    """The connections an answer keeps: between kept entities, modelled before derived, by id, at most the limit."""
    def between_kept(item: ProjectedOccurrence) -> bool:
        ends = connection_ends(item, read_access)
        return ends is not None and ends[0] in kept and ends[1] in kept

    candidates = sorted(
        (item for item in projection.items if item.item_kind == "connection" and between_kept(item)),
        key=lambda item: (item.certainty is not None, item.item_id),
    )
    return frozenset(item.item_id for item in candidates[:connection_limit])


@dataclass(frozen=True)
class RetainedProjection:
    """A projection cut to what an answer bounded by an entity limit carries, and what it left out."""

    projection: ViewpointProjection
    total_entity_count: int
    total_connection_count: int
    returned_entity_count: int
    returned_connection_count: int
    entity_limit: int
    connection_limit: int

    @property
    def truncated(self) -> bool:
        return (self.returned_entity_count, self.returned_connection_count) != (
            self.total_entity_count, self.total_connection_count,
        )


def retained_projection(
    projection: ViewpointProjection, limit: int, connection_limit: int, read_access: RepositoryReadAccess,
) -> RetainedProjection:
    """`projection` holding only the entities and connections an execution with these limits returns."""
    kept = retained_entity_ids(projection, limit)
    kept_connections = retained_connection_ids(projection, kept, connection_limit, read_access)
    items = tuple(
        item for item in projection.items
        if item.item_id in (kept if item.item_kind == "entity" else kept_connections)
    )
    return RetainedProjection(
        projection=replace(projection, items=items),
        total_entity_count=sum(1 for item in projection.items if item.item_kind == "entity"),
        total_connection_count=sum(1 for item in projection.items if item.item_kind == "connection"),
        returned_entity_count=sum(1 for item in items if item.item_kind == "entity"),
        returned_connection_count=sum(1 for item in items if item.item_kind == "connection"),
        entity_limit=limit,
        connection_limit=connection_limit,
    )
