from __future__ import annotations

from typing import Literal

from src.application.document_links import DocumentEntityReference
from src.application.ports import ReadableArtifactStore
from src.application.read_models import EntityContextConnection
from src.domain.ontology_representation.artifact_types import (
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    ScratchpadRecord,
)

from ._combined_support import dispatch_both, merge_sorted, sum_count_dicts, sum_tuple


class CombinedGraphMixin:
    """RelationshipGraph — connections never span repos (GRF proxy guarantee), so every
    method here is a plain concat/merge/sum; the SQLite-backed subset dispatches
    concurrently via the shared executor (REQ@1782080517.IIl8-4)."""

    _engagement: ReadableArtifactStore
    _enterprise: ReadableArtifactStore

    def candidate_connections_for_entities(self, entity_ids: list[str]) -> list[EntityContextConnection]:
        left, right = dispatch_both(
            lambda store: store.candidate_connections_for_entities(entity_ids), self._engagement, self._enterprise
        )
        return sorted([*left, *right], key=lambda r: r["artifact_id"])

    def connection_counts(self) -> dict[str, tuple[int, int, int]]:
        left, right = dispatch_both(lambda store: store.connection_counts(), self._engagement, self._enterprise)
        return sum_count_dicts(left, right)

    def connection_counts_for(self, entity_id: str) -> tuple[int, int, int]:
        left, right = dispatch_both(
            lambda store: store.connection_counts_for(entity_id), self._engagement, self._enterprise
        )
        return sum_tuple(left, right)

    def connection_counts_for_entities(
        self, entity_ids: list[str] | set[str] | frozenset[str]
    ) -> dict[str, tuple[int, int, int]]:
        left, right = dispatch_both(
            lambda store: store.connection_counts_for_entities(entity_ids), self._engagement, self._enterprise
        )
        return sum_count_dicts(left, right)

    def list_connections_by_types(self, types: frozenset[str]) -> list[ConnectionRecord]:
        left, right = dispatch_both(
            lambda store: store.list_connections_by_types(types), self._engagement, self._enterprise
        )
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def list_connections_by_types_for_entities(
        self,
        types: frozenset[str],
        entity_ids: list[str] | set[str] | frozenset[str],
    ) -> list[ConnectionRecord]:
        left, right = dispatch_both(
            lambda store: store.list_connections_by_types_for_entities(types, entity_ids),
            self._engagement,
            self._enterprise,
        )
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def find_connections_for(
        self,
        entity_id: str,
        *,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
    ) -> list[ConnectionRecord]:
        left, right = dispatch_both(
            lambda store: store.find_connections_for(entity_id, direction=direction, conn_type=conn_type),
            self._engagement,
            self._enterprise,
        )
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def diagrams_referencing_artifact(self, artifact_id: str) -> list[DiagramRecord]:
        left = self._engagement.diagrams_referencing_artifact(artifact_id)
        right = self._enterprise.diagrams_referencing_artifact(artifact_id)
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def scratchpads_referencing_artifact(self, artifact_id: str) -> list[ScratchpadRecord]:
        left = self._engagement.scratchpads_referencing_artifact(artifact_id)
        right = self._enterprise.scratchpads_referencing_artifact(artifact_id)
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def grf_references_to_entity(self, artifact_id: str) -> list[EntityRecord]:
        left = self._engagement.grf_references_to_entity(artifact_id)
        right = self._enterprise.grf_references_to_entity(artifact_id)
        return merge_sorted(left, right, lambda r: r.artifact_id)

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """Either tier's documents may link to an entity of either: a link addresses a file, not a tier."""
        left, right = dispatch_both(
            lambda store: store.document_links_to_entity(entity), self._engagement, self._enterprise
        )
        return sorted([*left, *right], key=lambda row: (row.document_id, row.start))

    def documents_referencing_entity(self, artifact_id: str) -> list[DocumentRecord]:
        """The documents of both tiers linking to the entity's file — asked by its record, so the tier that
        does not hold the entity is asked too, which asking each tier by the id could not do."""
        entity = self._engagement.get_entity(artifact_id) or self._enterprise.get_entity(artifact_id)
        if entity is None:
            return []
        linking = dict.fromkeys(row.document_id for row in self.document_links_to_entity(entity))
        return [
            found for document_id in linking
            if (found := self._engagement.get_document(document_id) or self._enterprise.get_document(document_id))
        ]

    def find_neighbors(
        self,
        entity_id: str,
        *,
        max_hops: int = 1,
        conn_type: str | None = None,
    ) -> dict[str, set[str]]:
        left, right = dispatch_both(
            lambda store: store.find_neighbors(entity_id, max_hops=max_hops, conn_type=conn_type),
            self._engagement,
            self._enterprise,
        )
        out = {key: set(value) for key, value in left.items()}
        for key, value in right.items():
            out.setdefault(key, set()).update(value)
        return out
