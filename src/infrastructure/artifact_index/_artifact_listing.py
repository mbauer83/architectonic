"""Filtered artifact listings over the index's in-memory records."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol, TypeVar

from src.application.artifacts._query_helpers import (
    matches_connection,
    matches_connection_sets,
    matches_diagram,
    matches_diagram_sets,
    matches_document_sets,
    matches_entity,
    matches_entity_sets,
    to_set,
)
from src.domain.ontology_representation.artifact_types import (
    ArtifactSummary,
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    summary_from_connection,
    summary_from_diagram,
    summary_from_document,
    summary_from_entity,
)

if TYPE_CHECKING:
    from ._mem_store import _MemStore
    from ._rwlock import _RWLock

_Record = TypeVar("_Record", EntityRecord, ConnectionRecord, DiagramRecord, DocumentRecord)


class _ListingIndex(Protocol):
    _mem: _MemStore
    _lock: _RWLock

    def _ensure_loaded(self) -> None: ...


def _list_sorted(
    index: _ListingIndex, collection: dict[str, _Record], predicate: Callable[[_Record], bool],
) -> list[_Record]:
    index._ensure_loaded()
    with index._lock.reading():
        results = [v for v in collection.values() if predicate(v)]
    return sorted(results, key=lambda r: r.artifact_id)

class _ArtifactListing:
    """The filtered listings exposed by ArtifactIndex."""

    def list_entities(
        self: _ListingIndex,
        *,
        artifact_type: str | None = None,
        domain: str | None = None,
        subdomain: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[EntityRecord]:
        return _list_sorted(
            self,
            self._mem.entities,
            lambda r: matches_entity(
                r,
                artifact_type=artifact_type,
                domain=domain,
                subdomain=subdomain,
                status=status,
                group=group,
            ),
        )

    def list_connections(
        self: _ListingIndex,
        *,
        conn_type: str | None = None,
        source: str | None = None,
        target: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[ConnectionRecord]:
        return _list_sorted(
            self,
            self._mem.connections,
            lambda r: matches_connection(
                r,
                conn_type=conn_type,
                source=source,
                target=target,
                status=status,
                group=group,
            ),
        )

    def list_diagrams(
        self: _ListingIndex,
        *,
        diagram_type: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[DiagramRecord]:
        return _list_sorted(
            self,
            self._mem.diagrams,
            lambda r: matches_diagram(
                r,
                diagram_type=diagram_type,
                status=status,
                group=group,
            ),
        )

    def list_documents(
        self: _ListingIndex,
        *,
        doc_type: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[DocumentRecord]:
        return _list_sorted(
            self,
            self._mem.documents,
            lambda r: matches_document_sets(r, to_set(doc_type), to_set(status))
            and (group is None or r.group == group),
        )

    def list_artifacts(
        self: _ListingIndex,
        *,
        artifact_type: str | list[str] | None = None,
        domain: str | list[str] | None = None,
        status: str | list[str] | None = None,
        include_entities: bool = True,
        include_connections: bool = False,
        include_diagrams: bool = False,
        include_documents: bool = False,
    ) -> list[ArtifactSummary]:
        self._ensure_loaded()
        types = to_set(artifact_type)
        domains = {d.lower() for d in to_set(domain)}
        statuses = to_set(status)
        with self._lock.reading():
            out: list[ArtifactSummary] = [
                summary_from_entity(r)
                for r in self._mem.entities.values()
                if include_entities and matches_entity_sets(r, types, domains, statuses)
            ]
            if include_connections:
                out.extend(
                    summary_from_connection(r)
                    for r in self._mem.connections.values()
                    if matches_connection_sets(r, types, statuses)
                )
            if include_diagrams:
                out.extend(
                    summary_from_diagram(r)
                    for r in self._mem.diagrams.values()
                    if matches_diagram_sets(r, types, statuses)
                )
            if include_documents:
                out.extend(
                    summary_from_document(r)
                    for r in self._mem.documents.values()
                    if matches_document_sets(r, types, statuses)
                )
        return sorted(out, key=lambda s: s.artifact_id)
