"""Scope-aware registry queries over _MemStore — injected into ArtifactIndex."""

from __future__ import annotations

import sqlite3
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Callable, Protocol

from src.domain.artifact_id import stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord

from ._mem_store import _MemStore
from ._rwlock import _RWLock
from ._sqlite_queries import ids_in_scope


class _Located(Protocol):
    @property
    def path(self) -> Path: ...


def _own_file(record: _Located) -> Path | None:
    """The file an indexed record is the content of — none for a record a diagram holds."""
    return None if isinstance(record, EntityRecord) and record.host_diagram_id else record.path


class _ScopeRegistry:
    """Provides entity/connection registry lookups filtered by repo scope.

    Receives the shared _MemStore, RWLock, and an ensure_loaded callback so it
    stays fully in sync with the owning ArtifactIndex without coupling to it.
    """

    def __init__(
        self,
        mem: _MemStore,
        lock: _RWLock,
        ensure_loaded: Callable[[], None],
        reader: Callable[[], AbstractContextManager[sqlite3.Connection]],
        generation: Callable[[], int] = lambda: -1,
    ) -> None:
        self._mem = mem
        self._lock = lock
        self._ensure_loaded = ensure_loaded
        self._reader = reader
        self._generation = generation
        #: (table, scope) → the model generation it was read at, and the ids.
        self._ids_by_scope: dict[tuple[str, str], tuple[int, frozenset[str]]] = {}

    def _ids_in(self, table: str, scope: str) -> set[str]:
        """The ids of `table`'s records whose file lies in `scope`, read once per state of the model.

        Asked on every write — "is this end an enterprise entity". Each record's scope is stored with it
        when it is indexed, so the answer is a read of that column, not a resolution of every record's
        path: on a tenfold repository the path walk made adding one relation seven times slower. The
        answer changes only when the model does, and the index counts those changes; a registry given no
        counter (-1) reads it every time.
        """
        self._ensure_loaded()
        with self._lock.reading():
            generation = self._generation()
            known = self._ids_by_scope.get((table, scope))
            if known is None or generation < 0 or known[0] != generation:
                with self._reader() as conn:
                    known = (generation, ids_in_scope(conn, table, scope))
                self._ids_by_scope[(table, scope)] = known
            return set(known[1])

    # ── Full ID sets ──────────────────────────────────────────────────────────

    def entity_ids(self) -> set[str]:
        self._ensure_loaded()
        with self._lock.reading():
            return set(self._mem.entities)

    def connection_ids(self) -> set[str]:
        self._ensure_loaded()
        with self._lock.reading():
            return set(self._mem.connections)

    # ── Scope-filtered ID sets ────────────────────────────────────────────────

    def enterprise_entity_ids(self) -> set[str]:
        return self._ids_in("entities", "enterprise")

    def engagement_entity_ids(self) -> set[str]:
        return self._ids_in("entities", "engagement")

    def enterprise_connection_ids(self) -> set[str]:
        return self._ids_in("connections", "enterprise")

    def engagement_connection_ids(self) -> set[str]:
        return self._ids_in("connections", "engagement")

    def enterprise_document_ids(self) -> set[str]:
        return self._ids_in("documents", "enterprise")

    def enterprise_diagram_ids(self) -> set[str]:
        return self._ids_in("diagrams", "enterprise")

    # ── Status and file lookups ───────────────────────────────────────────────

    def entity_status(self, artifact_id: str) -> str | None:
        self._ensure_loaded()
        with self._lock.reading():
            r = self._mem.entities.get(artifact_id)
            return r.status if r is not None else None

    def entity_statuses(self) -> dict[str, str]:
        self._ensure_loaded()
        with self._lock.reading():
            return {aid: r.status for aid, r in self._mem.entities.items()}

    def connection_status(self, artifact_id: str) -> str | None:
        self._ensure_loaded()
        with self._lock.reading():
            r = self._mem.connections.get(artifact_id)
            return r.status if r is not None else None

    def find_file_by_id(self, artifact_id: str) -> Path | None:
        """Resolve any artifact id to its indexed file path, group subdirectory included.

        Honours the port contract for every standalone artifact kind — entities, diagrams,
        and documents — rather than entities alone, so callers resolve a diagram or document
        in a group collection (or other subdirectory) instead of assuming a flat layout. A record a
        diagram holds is not a standalone artifact: it has no file of its own, and answering its host
        diagram's file let an entity delete unlink the whole diagram.

        Also accepts the short (rename-stable) id form — no trailing ``.slug`` — via
        ``_mem.canonical_id``, the same canonicalization ``ArtifactIndex.read_artifact``/
        ``summarize_artifact`` already apply for reads; every current write-path caller
        (``resolve_diagram_source_path``, entity delete) gets short-id tolerance from this
        one place rather than each needing its own. Deliberately narrower than
        ``canonical_id``'s own general tolerance: a full id whose *slug* is merely stale
        (renamed elsewhere, not just short-form) still misses here — that reconciliation is
        reserved for the explicit ``resolve_artifact``/``artifact_admin_reindex`` path, not
        silently absorbed into ordinary file lookups.
        """
        self._ensure_loaded()
        with self._lock.reading():
            candidate_key = (
                self._mem.canonical_id(artifact_id) if stable_id(artifact_id) == artifact_id else artifact_id
            )
            if candidate_key in self._mem.candidate_paths:
                return self._mem.candidate_paths[candidate_key]
            for table in (self._mem.entities, self._mem.diagrams, self._mem.documents, self._mem.icons):
                r = table.get(artifact_id)
                if r is not None:
                    return _own_file(r)
            if stable_id(artifact_id) == artifact_id:
                resolved_id = self._mem.canonical_id(artifact_id)
                if resolved_id != artifact_id:
                    for table in (self._mem.entities, self._mem.diagrams, self._mem.documents, self._mem.icons):
                        r = table.get(resolved_id)
                        if r is not None:
                            return _own_file(r)
            return None
