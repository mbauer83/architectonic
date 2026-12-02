"""The relations, references and neighbourhoods of a store, as one reader may see them."""

from __future__ import annotations

from typing import Literal

from src.application.artifacts._scoped_visibility import ScopedVisibility
from src.application.artifacts.neighbour_walk import element_adjacency, neighbours_by_distance
from src.application.modeling.enterprise_reference import proxied_targets, through_proxy
from src.application.read_models import (
    EntityContextConnection,
    EntityContextConnections,
    EntityContextCounts,
    EntityContextReadModel,
)
from src.domain.ontology_representation.artifact_types import (
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    ScratchpadRecord,
)

_EntityIds = list[str] | set[str] | frozenset[str]
_NO_COUNTS = (0, 0, 0)


class ScopedRelations(ScopedVisibility):
    """Relations with a hidden end are not shown, counted or walked."""

    def read_entity_context(self, artifact_id: str) -> EntityContextReadModel | None:
        context = self._inner.read_entity_context(artifact_id) if self._sees_entity_id(artifact_id) else None
        if context is None:
            return None
        held = context["connections"]
        seen: EntityContextConnections = {
            "outbound": self._seen_context(held["outbound"]),
            "inbound": self._seen_context(held["inbound"]),
            "symmetric": self._seen_context(held["symmetric"]),
        }
        counts: EntityContextCounts = {
            "conn_in": len(seen["inbound"]), "conn_out": len(seen["outbound"]), "conn_sym": len(seen["symmetric"]),
        }
        return {**context, "connections": seen, "counts": counts}

    def _seen_context(self, found: list[EntityContextConnection]) -> list[EntityContextConnection]:
        return [one for one in found if one["artifact_id"] in self._connections]

    def candidate_connections_for_entities(self, entity_ids: list[str]) -> list[EntityContextConnection]:
        asked = [entity_id for entity_id in entity_ids if entity_id in self._entities]
        found = self._inner.candidate_connections_for_entities(asked)
        return [one for one in found if one["artifact_id"] in self._connections]

    def _touched_by_a_hidden_relation(self) -> frozenset[str]:
        hidden = self._all_connections.keys() - self._connections
        return frozenset(end for artifact_id in hidden for end in (
            self._all_connections[artifact_id].source, self._all_connections[artifact_id].target,
        ))

    def connection_counts_for(self, entity_id: str) -> tuple[int, int, int]:
        """The entity's counts over the relations the reader sees, in the store's own order.

        The store keeps them precomputed. Where no hidden relation touches the entity they are the
        store's; otherwise they are counted from its context, which classifies each relation as the
        store does."""
        if not self._sees_entity_id(entity_id):
            return _NO_COUNTS
        if entity_id not in self._touched_by_a_hidden_relation():
            return self._inner.connection_counts_for(entity_id)
        context = self.read_entity_context(entity_id)
        if context is None:
            return _NO_COUNTS
        counts = context["counts"]
        return (counts["conn_in"], counts["conn_sym"], counts["conn_out"])

    def connection_counts_for_entities(self, entity_ids: _EntityIds) -> dict[str, tuple[int, int, int]]:
        return {
            entity_id: self.connection_counts_for(entity_id)
            for entity_id in entity_ids if entity_id in self._entities
        }

    def connection_counts(self) -> dict[str, tuple[int, int, int]]:
        touched = self._touched_by_a_hidden_relation()
        counts = {
            entity_id: found for entity_id, found in self._inner.connection_counts().items()
            if entity_id in self._entities and entity_id not in touched
        }
        counts.update({entity_id: self.connection_counts_for(entity_id) for entity_id in touched & self._entities})
        return counts

    def list_connections_by_types(self, types: frozenset[str]) -> list[ConnectionRecord]:
        return self._seen_connections(self._inner.list_connections_by_types(types))

    def list_connections_by_types_for_entities(
        self, types: frozenset[str], entity_ids: _EntityIds,
    ) -> list[ConnectionRecord]:
        return self._seen_connections(self._inner.list_connections_by_types_for_entities(types, entity_ids))

    def find_connections_for(
        self, entity_id: str, *, direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
    ) -> list[ConnectionRecord]:
        if not self._sees_entity_id(entity_id):
            return []
        return self._seen_connections(
            self._inner.find_connections_for(entity_id, direction=direction, conn_type=conn_type)
        )

    def diagrams_referencing_artifact(self, artifact_id: str) -> list[DiagramRecord]:
        if not self._sees_id(artifact_id):
            return []
        found = self._inner.diagrams_referencing_artifact(artifact_id)
        return [record for record in found if self._sees_diagram(record)]

    def scratchpads_referencing_artifact(self, artifact_id: str) -> list[ScratchpadRecord]:
        if not self._sees_id(artifact_id):
            return []
        found = self._inner.scratchpads_referencing_artifact(artifact_id)
        return [record for record in found if self._admits("scratchpad", record)]

    def grf_references_to_entity(self, artifact_id: str) -> list[EntityRecord]:
        if not self._sees_entity_id(artifact_id):
            return []
        found = self._inner.grf_references_to_entity(artifact_id)
        return [record for record in found if record.artifact_id in self._entities]

    def documents_referencing_entity(self, artifact_id: str) -> list[DocumentRecord]:
        if not self._sees_entity_id(artifact_id):
            return []
        found = self._inner.documents_referencing_entity(artifact_id)
        return [record for record in found if self._admits("document", record)]

    def find_neighbors(
        self, entity_id: str, *, max_hops: int = 1, conn_type: str | None = None,
    ) -> dict[str, set[str]]:
        """Entities by their distance from `entity_id`, walking only relations the reader sees — a walk
        through a hidden relation would name what lies behind it.

        Read as the reader's model reads (`artifact_index.element_view`): a promoted element is one element by
        its original id, so a relation its engagement holds at the proxy is the element's, a walk steps through
        it to either tier, and no neighbour is named by a proxy's id.

        Only where the reader reads the original, though: the walk never names an element its reader cannot
        read. To a reader who sees the proxy and not the original, the proxy is the element."""
        if max_hops < 1 or not self._sees_entity_id(entity_id):
            return {}
        proxies = {
            proxy: original for proxy, original in proxied_targets(self._inner).items()
            if self._sees_entity_id(original)
        }
        edges = element_adjacency(
            (self._all_connections[artifact_id] for artifact_id in self._connections), proxies, conn_type,
        )
        original = through_proxy(entity_id, self._inner)[0]
        start = original if self._sees_entity_id(original) else entity_id
        return neighbours_by_distance(start, max_hops, lambda at: edges.get(at, ()))
