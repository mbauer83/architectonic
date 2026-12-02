"""The artifact store as one reader may see it.

A repository read with a restricted `VisibilityScope` reads through this wrapper and through nothing
else, so what a reader is not shown is decided in one place for every question the store can be asked —
a lookup, a list, a search, a neighbourhood, a count. Every method of the store's interface is answered
here explicitly; a fitness function holds that none is left to fall through.

What is visible:

* an **entity**, a **document**, an **icon**, a **scratchpad** or one of its notes: where the scope admits
  its tier, kind and group;
* a **connection**: where the scope admits it *and both its ends are visible*. A relation with a hidden
  end is not shown from the visible one, and its id appears nowhere — not in a list, not in a
  neighbourhood, not in a count;
* a **diagram**: where the scope admits it *and every model entity it shows is visible*.

Lists are filtered before anything above the store ranks or pages them, so a page is as full as the
reader's own content makes it. A search asks the index for more until it has that many visible rows.

Hidden content is absent, not refused: a lookup answers as it does for an id that does not exist.

The entities and connections a reader sees are worked out once per wrapper — which lives for one request
— from one listing of each, and every other answer is membership in those sets.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Literal

from src.application.artifacts._scoped_relations import ScopedRelations
from src.application.artifacts.visibility import VisibilityScope
from src.application.document_links import DocumentEntityReference
from src.application.ports import Candidate, ReadableArtifactStore
from src.application.read_models import ReadModelVersion
from src.domain.icons.icon_record import IconRecord
from src.domain.ontology_representation.artifact_types import (
    ArtifactSummary,
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    RepoMount,
    ScratchpadNoteRecord,
    ScratchpadRecord,
)
from src.domain.search_records import ALL_SEARCHABLE_KINDS, KeywordRow

_Tier = Literal["enterprise", "engagement", "unknown"]
#: How many times a search may ask the index for a larger window before settling for what it has.
_SEARCH_ROUNDS = 5


class ScopedStore(ScopedRelations):
    """`inner`, answering only for what `scope` admits."""

    # -- lookups ------------------------------------------------------------------------------------

    def get_entity(self, artifact_id: str) -> EntityRecord | None:
        record = self._inner.get_entity(artifact_id)
        return record if record is not None and self._sees_entity(record) else None

    def get_connection(self, artifact_id: str) -> ConnectionRecord | None:
        record = self._inner.get_connection(artifact_id)
        return record if record is not None and record.artifact_id in self._connections else None

    def get_diagram(self, artifact_id: str) -> DiagramRecord | None:
        record = self._inner.get_diagram(artifact_id)
        return record if record is not None and self._sees_diagram(record) else None

    def get_document(self, artifact_id: str) -> DocumentRecord | None:
        record = self._inner.get_document(artifact_id)
        return record if record is not None and self._admits("document", record) else None

    def get_icon(self, artifact_id: str) -> IconRecord | None:
        record = self._inner.get_icon(artifact_id)
        return record if record is not None and self._admits("icon", record) else None

    def get_scratchpad(self, artifact_id: str) -> ScratchpadRecord | None:
        record = self._inner.get_scratchpad(artifact_id)
        return record if record is not None and self._admits("scratchpad", record) else None

    def get_scratchpad_note(self, artifact_id: str) -> ScratchpadNoteRecord | None:
        record = self._inner.get_scratchpad_note(artifact_id)
        return record if record is not None and self._admits("scratchpad", record) else None

    def read_artifact(
        self, artifact_id: str, *, mode: Literal["summary", "full"] = "summary", section: str | None = None,
    ) -> dict[str, object] | None:
        if not self._sees_id(artifact_id):
            return None
        return self._inner.read_artifact(artifact_id, mode=mode, section=section)

    def summarize_artifact(self, artifact_id: str) -> ArtifactSummary | None:
        return self._inner.summarize_artifact(artifact_id) if self._sees_id(artifact_id) else None

    def find_file_by_id(self, artifact_id: str) -> Path | None:
        return self._inner.find_file_by_id(artifact_id) if self._sees_id(artifact_id) else None

    def stats(self) -> dict[str, object]:
        """The store's own statistics, counted over what the reader sees."""
        entities = [self._all_entities[artifact_id] for artifact_id in self._entities]
        connections = [self._all_connections[artifact_id] for artifact_id in self._connections]
        diagrams, documents = self.list_diagrams(), self.list_documents()
        return {
            "entities": len(entities), "connections": len(connections),
            "diagrams": len(diagrams), "documents": len(documents),
            "entities_by_domain": dict(Counter(record.domain for record in entities)),
            "connections_by_type": dict(Counter(record.conn_type for record in connections)),
            "documents_by_type": dict(Counter(record.doc_type for record in documents)),
            "entities_by_group": dict(Counter(record.group for record in entities)),
            "diagrams_by_group": dict(Counter(record.group for record in diagrams)),
            "documents_by_group": dict(Counter(record.group for record in documents)),
        }

    # -- lists and search ---------------------------------------------------------------------------

    def list_entities(
        self, *, artifact_type: str | None = None, domain: str | None = None, subdomain: str | None = None,
        status: str | None = None, group: str | None = None,
    ) -> list[EntityRecord]:
        found = self._inner.list_entities(
            artifact_type=artifact_type, domain=domain, subdomain=subdomain, status=status, group=group,
        )
        return [record for record in found if record.artifact_id in self._entities]

    def list_connections(
        self, *, conn_type: str | None = None, source: str | None = None, target: str | None = None,
        status: str | None = None, group: str | None = None,
    ) -> list[ConnectionRecord]:
        return self._seen_connections(self._inner.list_connections(
            conn_type=conn_type, source=source, target=target, status=status, group=group,
        ))

    def list_diagrams(
        self, *, diagram_type: str | None = None, status: str | None = None, group: str | None = None,
    ) -> list[DiagramRecord]:
        found = self._inner.list_diagrams(diagram_type=diagram_type, status=status, group=group)
        return [record for record in found if self._sees_diagram(record)]

    def list_documents(
        self, *, doc_type: str | None = None, status: str | None = None, group: str | None = None,
    ) -> list[DocumentRecord]:
        found = self._inner.list_documents(doc_type=doc_type, status=status, group=group)
        return [record for record in found if self._admits("document", record)]

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """The links from documents the reader sees to an entity the reader sees: what reading every document the
        reader is listed would find."""
        if not self._sees_entity(entity):
            return []
        found = self._inner.document_links_to_entity(entity)
        seen = {
            document_id for document_id in {row.document_id for row in found}
            if (document := self._inner.get_document(document_id)) is not None and self._admits("document", document)
        }
        return [row for row in found if row.document_id in seen]

    def list_icons(self) -> list[IconRecord]:
        return [record for record in self._inner.list_icons() if self._admits("icon", record)]

    def list_scratchpads_indexed(
        self, *, status: str | None = None, group: str | None = None,
    ) -> list[ScratchpadRecord]:
        found = self._inner.list_scratchpads_indexed(status=status, group=group)
        return [record for record in found if self._admits("scratchpad", record)]

    def list_scratchpad_notes(
        self, *, scratchpad_id: str | None = None, status: str | None = None, group: str | None = None,
    ) -> list[ScratchpadNoteRecord]:
        found = self._inner.list_scratchpad_notes(scratchpad_id=scratchpad_id, status=status, group=group)
        return [record for record in found if self._admits("scratchpad", record)]

    def list_artifacts(
        self,
        *,
        artifact_type: str | list[str] | None = None,
        domain: str | list[str] | None = None,
        status: str | list[str] | None = None,
        include_entities: bool = True,
        include_connections: bool = False,
        include_diagrams: bool = False,
        include_documents: bool = False,
    ) -> list[ArtifactSummary]:
        found = self._inner.list_artifacts(
            artifact_type=artifact_type, domain=domain, status=status, include_entities=include_entities,
            include_connections=include_connections, include_diagrams=include_diagrams,
            include_documents=include_documents,
        )
        return [summary for summary in found if self._sees_id(summary.artifact_id)]

    def search_fts(
        self,
        query: str,
        *,
        limit: int,
        kinds: frozenset[str] = ALL_SEARCHABLE_KINDS,
        excluded_entity_types: frozenset[str] = frozenset(),
        visible_diagram_entity_types: frozenset[str] | None = None,
    ) -> list[KeywordRow]:
        """The best `limit` rows the reader may see: the index is asked for a wider window until that
        many are visible or it has no more, so hidden rows never cost the reader a place."""
        window, seen = limit, []
        for _ in range(_SEARCH_ROUNDS):
            rows = self._inner.search_fts(
                query, limit=window, kinds=kinds, excluded_entity_types=excluded_entity_types,
                visible_diagram_entity_types=visible_diagram_entity_types,
            )
            seen = [row for row in rows if self._sees_id(row.artifact_id)]
            if len(seen) >= limit or len(rows) < window:
                break
            window *= 4
        return seen[:limit]

    def find_entity_by_workspace_id(
        self, artifact_id: str, *, scope: Literal["both", "engagement", "enterprise"] = "both",
    ) -> EntityRecord | None:
        record = self._inner.find_entity_by_workspace_id(artifact_id, scope=scope)
        return record if record is not None and record.artifact_id in self._entities else None

    def find_entities_by_name(
        self, name: str, *, artifact_type: str | None = None,
        scope: Literal["both", "engagement", "enterprise"] = "both",
    ) -> list[EntityRecord]:
        found = self._inner.find_entities_by_name(name, artifact_type=artifact_type, scope=scope)
        return [record for record in found if record.artifact_id in self._entities]

    def diagrams_referencing_type_id(self, type_id: str) -> list[tuple[str, str, str]]:
        return [found for found in self._inner.diagrams_referencing_type_id(type_id) if self._sees_id(found[0])]

    # -- which repository, and status ---------------------------------------------------------------

    @property
    def repo_mounts(self) -> list[RepoMount]:
        return self._inner.repo_mounts

    @property
    def repo_roots(self) -> list[Path]:
        return self._inner.repo_roots

    @property
    def repo_root(self) -> Path:
        return self._inner.repo_root

    def scope_for_path(self, path: Path) -> _Tier:
        return self._inner.scope_for_path(path)

    def scope_of_entity(self, artifact_id: str) -> _Tier:
        return self._inner.scope_of_entity(artifact_id) if self._sees_entity_id(artifact_id) else "unknown"

    def scope_of_connection(self, artifact_id: str) -> _Tier:
        return self._inner.scope_of_connection(artifact_id) if self._sees_connection_id(artifact_id) else "unknown"

    def entity_status(self, artifact_id: str) -> str | None:
        return self._inner.entity_status(artifact_id) if self._sees_entity_id(artifact_id) else None

    def entity_statuses(self) -> dict[str, str]:
        return {
            artifact_id: status for artifact_id, status in self._inner.entity_statuses().items()
            if artifact_id in self._entities
        }

    def connection_status(self, artifact_id: str) -> str | None:
        return self._inner.connection_status(artifact_id) if self._sees_connection_id(artifact_id) else None

    # -- the index itself ---------------------------------------------------------------------------

    def refresh(self) -> None:
        self._inner.refresh()

    def close(self) -> None:
        self._inner.close()

    def read_model_version(self) -> ReadModelVersion:
        return self._inner.read_model_version()

    def entity_ids(self) -> set[str]:
        return set(self._entities)

    def connection_ids(self) -> set[str]:
        return set(self._connections)

    def enterprise_entity_ids(self) -> set[str]:
        return self._inner.enterprise_entity_ids() & self._entities

    def engagement_entity_ids(self) -> set[str]:
        return self._inner.engagement_entity_ids() & self._entities

    def enterprise_connection_ids(self) -> set[str]:
        return self._inner.enterprise_connection_ids() & self._connections

    def engagement_connection_ids(self) -> set[str]:
        return self._inner.engagement_connection_ids() & self._connections

    def enterprise_document_ids(self) -> set[str]:
        return {artifact_id for artifact_id in self._inner.enterprise_document_ids() if self._sees_id(artifact_id)}

    def enterprise_diagram_ids(self) -> set[str]:
        return {artifact_id for artifact_id in self._inner.enterprise_diagram_ids() if self._sees_id(artifact_id)}

    # -- identity maintenance -----------------------------------------------------------------------

    def find_all_by_stable_id(self, short: str) -> list[Candidate]:
        return [found for found in self._inner.find_all_by_stable_id(short) if self._sees_id(found.artifact_id)]

    def reconcile_short_id(self, short: str) -> None:
        """Maintenance of the identity map is the system's own, never a restricted reader's."""
        raise PermissionError("the identity map is reconciled with an unrestricted repository")

    def scan_duplicate_short_ids(self) -> dict[str, list[Path]]:
        """A duplicate scan names files; a restricted reader is told of none."""
        return {}


def read_through(store: ReadableArtifactStore, scope: VisibilityScope) -> ReadableArtifactStore:
    """`store` as a reader with `scope` reads it: itself for a reader of everything, and otherwise a scoped
    store over the whole one — never over another reader's, so a scope replaces a scope and cannot widen
    or narrow the one before it. `scope` has no default anywhere: the system's own reads say
    `UNRESTRICTED`, where it is meant."""
    whole = store.whole if isinstance(store, ScopedStore) else store
    return whole if scope.is_unrestricted else ScopedStore(whole, scope)
