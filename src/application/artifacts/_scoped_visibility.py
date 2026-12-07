"""Which of a store's content one reader sees — the judgement every scoped answer is made from."""

from __future__ import annotations

from collections.abc import Iterable
from functools import cached_property
from typing import Any

from src.application._diagram_entity_extraction import diagram_bound_entity_ids
from src.application.artifacts.visibility import VisibilityScope
from src.application.ports import ReadableArtifactStore
from src.domain.artifact_id import canonical_reference_key
from src.domain.diagrams.recorded_references import recorded_reference_keys
from src.domain.ontology_representation.artifact_types import ConnectionRecord, DiagramRecord, EntityRecord
from src.domain.repository.groups import UNCATEGORIZED
from src.domain.viewpoints.view_derivations import selected_ids


class ScopedVisibility:
    """What `scope` admits of `inner`, worked out once from one listing of entities and connections."""

    def __init__(self, inner: ReadableArtifactStore, scope: VisibilityScope) -> None:
        self._inner = inner
        self._scope = scope

    @property
    def whole(self) -> ReadableArtifactStore:
        """The store this one reads from, unfiltered."""
        return self._inner


    def _admits(self, kind: str, record: Any) -> bool:
        tier = self._inner.scope_for_path(record.path)
        if tier == "unknown":
            return False
        return self._scope.admits(
            tier, kind, getattr(record, "group", None) or UNCATEGORIZED,
            record.artifact_type if isinstance(record, EntityRecord) else None,
        )

    @cached_property
    def _all_entities(self) -> dict[str, EntityRecord]:
        return {record.artifact_id: record for record in self._inner.list_entities()}

    @cached_property
    def _entities(self) -> frozenset[str]:
        return frozenset(
            artifact_id for artifact_id, record in self._all_entities.items() if self._admits("entity", record)
        )

    @cached_property
    def _all_connections(self) -> dict[str, ConnectionRecord]:
        return {record.artifact_id: record for record in self._inner.list_connections()}

    @cached_property
    def _connections(self) -> frozenset[str]:
        seen = self._entities
        return frozenset(
            artifact_id for artifact_id, record in self._all_connections.items()
            if record.source in seen and record.target in seen and self._admits("connection", record)
        )

    @cached_property
    def _hidden_references(self) -> frozenset[str]:
        """Every entity and connection the reader does not see, keyed as a diagram's references are."""
        hidden = (self._all_entities.keys() - self._entities) | (self._all_connections.keys() - self._connections)
        return frozenset(canonical_reference_key(artifact_id) for artifact_id in hidden)

    def _sees_diagram(self, record: DiagramRecord) -> bool:
        if not self._admits("diagram", record):
            return False
        # What it draws, what it binds, and what its derivations select or set aside: each is read with it.
        recorded = (*diagram_bound_entity_ids(record.extra), *selected_ids(record.extra))
        shown = recorded_reference_keys(record.extra) | {canonical_reference_key(one) for one in recorded}
        return shown.isdisjoint(self._hidden_references)

    def _sees_id(self, artifact_id: str) -> bool:
        """Whether a reader may learn anything of `artifact_id`. An id of nothing is nothing to hide.

        The id is resolved by the store, which owns the spellings an id may be asked for in; the record
        it answers with is then judged as that record is in a list."""
        inner = self._inner
        if (entity := inner.get_entity(artifact_id)) is not None:
            return self._sees_entity(entity)
        if (connection := inner.get_connection(artifact_id)) is not None:
            return connection.artifact_id in self._connections
        if (diagram := inner.get_diagram(artifact_id)) is not None:
            return self._sees_diagram(diagram)
        if (document := inner.get_document(artifact_id)) is not None:
            return self._admits("document", document)
        if (icon := inner.get_icon(artifact_id)) is not None:
            return self._admits("icon", icon)
        if (pad := inner.get_scratchpad(artifact_id)) is not None:
            return self._admits("scratchpad", pad)
        if (note := inner.get_scratchpad_note(artifact_id)) is not None:
            return self._admits("scratchpad", note)
        return True

    def _sees_entity(self, record: EntityRecord) -> bool:
        if record.artifact_id in self._all_entities:
            return record.artifact_id in self._entities
        # A record a diagram holds is not among the listed entities; it is seen where its file is.
        return self._admits("entity", record)

    def _sees_entity_id(self, artifact_id: str) -> bool:
        if artifact_id in self._entities:
            return True
        record = self._inner.get_entity(artifact_id)  # another spelling of an id, or a held record
        return record is not None and self._sees_entity(record)

    def _sees_connection_id(self, artifact_id: str) -> bool:
        if artifact_id in self._connections:
            return True
        record = self._inner.get_connection(artifact_id)
        return record is not None and record.artifact_id in self._connections

    def _seen_connections(self, records: Iterable[ConnectionRecord]) -> list[ConnectionRecord]:
        return [record for record in records if record.artifact_id in self._connections]
