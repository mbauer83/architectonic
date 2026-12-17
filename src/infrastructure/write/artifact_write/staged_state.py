from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Literal

from src.application.artifacts.parsing import parse_diagram, parse_document, parse_entity, parse_outgoing_file
from src.application.document_links import DocumentEntityReference, links_by_target
from src.application.modeling.enterprise_reference import enterprise_target
from src.application.ports import Candidate, ReadableArtifactStore
from src.application.repo_path_helpers import drawn_from
from src.application.verification.artifact_verifier_types import entity_id_from_path
from src.config.repo_paths import MODEL
from src.domain.artifact_id import canonical_reference_key, stable_conn_id, stable_id
from src.domain.icons.icon_record import IconRecord
from src.domain.ontology_representation.artifact_types import (
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    ScratchpadRecord,
)
from src.domain.repository.artifact_location import artifact_kind_at, is_verified_kind, model_file_kind
from src.infrastructure.write.artifact_write.staged_lists import (
    CandidateListMixin,
    LiveReads,
    StagedRelationReads,
    matches_connection,
)
from src.infrastructure.write.artifact_write.staged_workspace import stage_named_path

#: The store each stage's write reads through, while the write holds it (`drawing_its_diagrams`).
_READ_THROUGH: dict[Path, StagedStore] = {}


def this_repository_as_staged(staged_root: Path) -> StagedStore | None:
    """What the write holding the stage at *staged_root* has made of its own repository so far: the live
    index of that repository alone, with what the write has staged over it. None for a tree no write
    holds that way.

    For the questions a write asks apart from itself — is this random part taken, is this name — inside
    a batch or a canvas save. They were asked of an index of the stage, which was built by scanning the
    whole repository again (about 0.9 s on the self-model) to learn what this store already holds. The
    enterprise repository a canvas save reads beside its own is not asked, as an index of the stage
    did not hold it either."""
    held = _READ_THROUGH.get(staged_root.resolve())
    return None if held is None else held.over_its_own_repository()


class StagedStore(CandidateListMixin, StagedRelationReads, LiveReads):
    def __init__(
        self,
        *,
        live: ReadableArtifactStore,
        live_root: Path,
        staged_root: Path,
        touched_paths: set[Path],
        domain_names: frozenset[str],
    ) -> None:
        self._live = live
        self.repo_roots = [staged_root]
        self.repo_root = staged_root
        self.repo_mounts = live.repo_mounts
        self._live_root = live_root.resolve()
        self._staged_root = staged_root.resolve()
        self._entities: dict[str, EntityRecord] = {}
        self._connections: dict[str, ConnectionRecord] = {}
        self._diagrams: dict[str, DiagramRecord] = {}
        self._documents: dict[str, DocumentRecord] = {}
        self._deleted_entities: set[str] = set()
        self._deleted_connections: set[str] = set()
        self._deleted_diagrams: set[str] = set()
        self._deleted_documents: set[str] = set()
        #: Held, not copied: the stage's writer adds to it, and `as_it_stands` reads what it holds then.
        self._touched = touched_paths
        self._domain_names = domain_names
        for path in sorted(touched_paths):
            self._absorb_touched_path(path.resolve(), domain_names=domain_names)

    def as_it_stands(self) -> StagedStore:
        """The stage read again: a reading takes in what was written when it was made, so an operation that
        writes and then asks what its writes left reads the stage afresh."""
        return StagedStore(
            live=self._live, live_root=self._live_root, staged_root=self._staged_root,
            touched_paths=self._touched, domain_names=self._domain_names,
        )

    def over_its_own_repository(self) -> StagedStore:
        """The stage as it stands, over the index of its live repository alone."""
        from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415 — the index writes stages

        return StagedStore(
            live=shared_artifact_index([self._live_root]), live_root=self._live_root, staged_root=self._staged_root,
            touched_paths=self._touched, domain_names=self._domain_names,
        )

    @contextmanager
    def drawing_its_diagrams(self) -> Iterator[None]:
        """While this holds, a diagram in the stage is joined to its picture through the stage as it stands
        when the picture is drawn (`as_it_stands`): the live records, and what the write has staged over
        them — an element it created among them. And what the write asks apart from itself is asked of the
        same stage (`this_repository_as_staged`).

        Without it, the picture of a diagram written here was joined through an index of the stage, built
        from scratch on every save by scanning the whole repository again.
        """
        with drawn_from(self._staged_root, self._staged_root, records=self.as_it_stands):
            _READ_THROUGH[self._staged_root] = self
            try:
                yield
            finally:
                _READ_THROUGH.pop(self._staged_root, None)

    def _absorb_touched_path(self, path: Path, *, domain_names: frozenset[str]) -> None:
        rel = self._rel_from_staged(path)
        if rel is None:
            return
        live_path = self._live_root / rel
        kind = artifact_kind_at(rel)
        if kind is None or not is_verified_kind(kind):
            return  # not content a bulk write verifies
        match kind:
            case "connection":
                self._deleted_connections.update(c.artifact_id for c in parse_outgoing_file(live_path))
                self._connections.update((c.artifact_id, c) for c in parse_outgoing_file(path))
            case "diagram":
                if (old := self._live.get_diagram(live_path.stem)) is not None:
                    self._deleted_diagrams.add(old.artifact_id)
                if path.exists() and (new := parse_diagram(path)) is not None:
                    self._diagrams[new.artifact_id] = new
            case "document":
                if (old_doc := self._live.get_document(live_path.stem)) is not None:
                    self._deleted_documents.add(old_doc.artifact_id)
                if path.exists() and (new_doc := parse_document(path)) is not None:
                    self._documents[new_doc.artifact_id] = new_doc
            case "entity":
                self._absorb_entity(path, live_path, domain_names=domain_names)
            case _:
                # A kind the verifier takes and this overlay keeps no staged records of — an icon,
                # today. The match used to have no arm for it and passed over the file in silence,
                # leaving every lookup of what was written to answer from the live repository.
                raise ValueError(
                    f"A staged write touched {rel}, a file of the {kind} kind. The staging overlay keeps no "
                    f"{kind} records, so the batch could only be verified against the live "
                    f"repository's; write a {kind} through its own tool, outside a batch."
                )

    def _absorb_entity(self, path: Path, live_path: Path, *, domain_names: frozenset[str]) -> None:
        self._deleted_entities.add(entity_id_from_path(live_path))
        model_root = self._model_root_for(path)
        if path.exists() and model_root is not None:
            new = parse_entity(path, model_root, domain_names=domain_names)
            if new is not None:
                self._entities[new.artifact_id] = new

    def _rel_from_staged(self, path: Path) -> Path | None:
        try:
            return path.relative_to(self._staged_root)
        except ValueError:
            return None

    def _in_stage(self, path: Path) -> Path:
        """Where the live file at *path* stands in the stage, named and not brought in; *path* itself for
        a file outside the live repository (the enterprise's, served beside it)."""
        try:
            return self._staged_root / path.resolve().relative_to(self._live_root)
        except ValueError:
            return path

    def _staged_path_for_live(self, path: Path) -> Path:
        """`_in_stage`, with the live file brought in: for a file a caller has located to open or change."""
        staged_path = self._in_stage(path)
        if staged_path == path:
            return path
        # By name, so that what the transaction has removed stays removed: locating a live entity's
        # file must not bring back the outgoing file an earlier item of the batch emptied.
        if model_file_kind(path) == "entity":
            stage_named_path(staged_path.with_suffix(".outgoing.md"))
        return stage_named_path(staged_path)

    def _model_root_for(self, path: Path) -> Path | None:
        parts = self._rel_from_staged(path)
        if parts is None or MODEL not in parts.parts:
            return None
        idx = parts.parts.index(MODEL)
        return self._staged_root.joinpath(*parts.parts[: idx + 1])

    # A record read through the stage names where its file stands there, without copying the file in.
    # A record is what was parsed from the file: the verifier asks for every element's to learn the alias
    # it states, a drawing for each member's, and none of them opens the file. Copying on each lookup
    # brought ~1,100 files into the stage of every diagram save on the self-model (~1.1 s), to be read by
    # nobody. A caller that opens or changes a live file locates it by `find_file_by_id` (or
    # `find_all_by_stable_id`), which brings it in; a removal or a rename brings it in where it is made
    # (`repository_files`); a write of a whole file needs nothing brought in.

    def _map_entity(self, rec: EntityRecord | None) -> EntityRecord | None:
        return None if rec is None else replace(rec, path=self._in_stage(rec.path))

    def _map_connection(self, rec: ConnectionRecord | None) -> ConnectionRecord | None:
        return None if rec is None else replace(rec, path=self._in_stage(rec.path))

    def _map_diagram(self, rec: DiagramRecord | None) -> DiagramRecord | None:
        return None if rec is None else replace(rec, path=self._in_stage(rec.path))

    def _map_document(self, rec: DocumentRecord | None) -> DocumentRecord | None:
        return None if rec is None else replace(rec, path=self._in_stage(rec.path))

    def refresh(self) -> None:
        return None

    def close(self) -> None:
        """Nothing to release: this store overlays staged records on a live one it does not own.

        Not delegated to `self._live` on purpose. A staging overlay is created and discarded per bulk
        write while the live index outlives every one of them, so closing the overlay must not close
        the index underneath it — that would be a use-after-close for the next caller.
        """
        return None

    def read_model_version(self):
        return self._live.read_model_version()

    def entity_ids(self) -> set[str]:
        return (self._live.entity_ids() - self._deleted_entities) | set(self._entities)

    def connection_ids(self) -> set[str]:
        return (self._live.connection_ids() - self._deleted_connections) | set(self._connections)

    def enterprise_entity_ids(self) -> set[str]:
        return (self._live.enterprise_entity_ids() - self._deleted_entities) | set(self._entities)

    def engagement_entity_ids(self) -> set[str]:
        return (self._live.engagement_entity_ids() - self._deleted_entities) | set(self._entities)

    def enterprise_connection_ids(self) -> set[str]:
        return self._live.enterprise_connection_ids() - self._deleted_connections

    def engagement_connection_ids(self) -> set[str]:
        return (self._live.engagement_connection_ids() - self._deleted_connections) | set(self._connections)

    def enterprise_document_ids(self) -> set[str]:
        return self._live.enterprise_document_ids() - self._deleted_documents

    def enterprise_diagram_ids(self) -> set[str]:
        return self._live.enterprise_diagram_ids() - self._deleted_diagrams

    # The four getters below ask the staged records *before* the superseded set. A touched file
    # sets its live record aside whether the batch rewrote it or removed it, so the set alone cannot
    # tell the two apart — a staged record can. Asked the other way round, every artifact the batch
    # had just written read as absent, which is how a document lost its reference to an entity
    # created beside it.

    def get_entity(self, artifact_id: str) -> EntityRecord | None:
        if (staged := self._entities.get(artifact_id)) is not None:
            return staged
        # A rename changes the slug. Diagram membership and connection endpoints may still carry
        # the previous spelling until their owning files are rewritten.
        for entity in self._entities.values():
            if stable_id(entity.artifact_id) == stable_id(artifact_id):
                return entity
        if artifact_id in self._deleted_entities:
            return None
        return self._map_entity(self._live.get_entity(artifact_id))

    def get_connection(self, artifact_id: str) -> ConnectionRecord | None:
        # `_deleted_connections`/`_connections` are always keyed by the canonical
        # (stale-slug-free) connection id — parse_outgoing_file builds every
        # ConnectionRecord.artifact_id that way. A caller may still query with a
        # stale-slug or otherwise non-canonical endpoint form (e.g. a diagram's
        # `connection-ids-used` entry written before a rename), so the query is
        # normalized the same way before either membership check.
        canonical = stable_conn_id(artifact_id)
        if (staged := self._connections.get(artifact_id) or self._connections.get(canonical)) is not None:
            return staged
        if artifact_id in self._deleted_connections or canonical in self._deleted_connections:
            return None
        return self._map_connection(self._live.get_connection(artifact_id))

    def get_diagram(self, artifact_id: str) -> DiagramRecord | None:
        if (staged := self._diagrams.get(artifact_id)) is not None:
            return staged
        if artifact_id in self._deleted_diagrams:
            return None
        return self._map_diagram(self._live.get_diagram(artifact_id))

    def get_document(self, artifact_id: str) -> DocumentRecord | None:
        if (staged := self._documents.get(artifact_id)) is not None:
            return staged
        if artifact_id in self._deleted_documents:
            return None
        return self._map_document(self._live.get_document(artifact_id))

    def get_icon(self, artifact_id: str) -> IconRecord | None:
        return self._live.get_icon(artifact_id)  # icon bytes are immutable; a batch writes none yet

    def find_file_by_id(self, artifact_id: str) -> Path | None:
        if artifact_id in self._entities:
            staged = self._entities[artifact_id]
            # a record a diagram holds has no file of its own (the index's rule, B109)
            return None if staged.host_diagram_id else staged.path
        if artifact_id in self._connections:
            return self._connections[artifact_id].path
        if artifact_id in self._diagrams:
            return self._diagrams[artifact_id].path
        if artifact_id in self._documents:
            return self._documents[artifact_id].path
        deleted = self._deleted_entities | self._deleted_connections | self._deleted_diagrams | self._deleted_documents
        if artifact_id in deleted:
            return None
        path = self._live.find_file_by_id(artifact_id)
        return self._staged_path_for_live(path) if path is not None else None

    def entity_status(self, artifact_id: str) -> str | None:
        rec = self._entities.get(artifact_id)
        return rec.status if rec is not None else self._live.entity_status(artifact_id)

    def entity_statuses(self) -> dict[str, str]:
        statuses = {k: v for k, v in self._live.entity_statuses().items() if k not in self._deleted_entities}
        statuses.update({k: v.status for k, v in self._entities.items()})
        return statuses

    def connection_status(self, artifact_id: str) -> str | None:
        rec = self._connections.get(artifact_id)
        return rec.status if rec is not None else self._live.connection_status(artifact_id)

    def find_connections_for(
        self,
        entity_id: str,
        *,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
    ) -> list[ConnectionRecord]:
        live = [r for r in self._live.find_connections_for(entity_id, direction=direction, conn_type=conn_type)]
        overlay = [r for r in self._connections.values() if matches_connection(r, entity_id, direction, conn_type)]
        mapped = [self._map_connection(r) for r in live if r.artifact_id not in self._deleted_connections]
        return [r for r in mapped if r is not None] + overlay

    def diagrams_referencing_artifact(self, artifact_id: str) -> list[DiagramRecord]:
        live = [
            d for d in self._live.diagrams_referencing_artifact(artifact_id)
            if d.artifact_id not in self._deleted_diagrams
        ]
        mapped = [self._map_diagram(d) for d in live]
        return [d for d in mapped if d is not None] + [
            d for d in self._diagrams.values() if _diagram_refs(d, artifact_id)
        ]

    def documents_referencing_entity(self, artifact_id: str) -> list[DocumentRecord]:
        """The live documents linking to the entity, less those the batch rewrote or removed, and the
        documents the batch wrote that link to it — read from their staged prose, as the index reads
        a document it holds."""
        entity = self.get_entity(artifact_id)
        staged = [] if entity is None else [d for d in self._documents.values() if _links_to(d, entity.path)]
        return [
            d for d in self._live.documents_referencing_entity(artifact_id)
            if d.artifact_id not in self._deleted_documents
        ] + staged

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """The links to *entity*'s file, by the rule of the method above.

        The live index keys a link by the file it addresses in the live tree, so the entity is looked
        up there at its live location; a staged document's links address the staged tree.
        """
        rel = self._rel_from_staged(entity.path.resolve())
        at_live = entity if rel is None else replace(entity, path=self._live_root / rel)
        live = [
            row for row in self._live.document_links_to_entity(at_live)
            if row.document_id not in self._deleted_documents
        ]
        target = entity.path.resolve()
        return live + [row for d in self._documents.values() for row in links_by_target(d).get(target, ())]

    def scratchpads_referencing_artifact(self, artifact_id: str) -> list[ScratchpadRecord]:
        """The live answer, unchanged by anything staged.

        The batch surface neither creates nor edits scratchpads — a pad is written through its own
        tools — so nothing staged here can add a referencing pad or take one away. Stated rather than
        left to `documents_referencing_entity`'s neighbouring reasoning, because that one *does* have a
        deletion set to honour and this one has none.
        """
        return self._live.scratchpads_referencing_artifact(artifact_id)

    def grf_references_to_entity(self, artifact_id: str) -> list[EntityRecord]:
        live = [
            e for e in self._live.grf_references_to_entity(artifact_id)
            if e.artifact_id not in self._deleted_entities
        ]
        mapped = [self._map_entity(e) for e in live]
        return [e for e in mapped if e is not None] + [
            e for e in self._entities.values() if enterprise_target(e.extra) == artifact_id
        ]

    def scope_for_path(self, path: Path) -> Literal["enterprise", "engagement", "unknown"]:
        rel = self._rel_from_staged(path.resolve())
        return self._live.scope_for_path(self._live_root / rel) if rel is not None else self._live.scope_for_path(path)

    def scope_of_entity(self, artifact_id: str) -> Literal["enterprise", "engagement", "unknown"]:
        path = self.find_file_by_id(artifact_id)
        return self.scope_for_path(path) if path is not None else "unknown"

    def scope_of_connection(self, artifact_id: str) -> Literal["enterprise", "engagement", "unknown"]:
        path = self.find_file_by_id(artifact_id)
        return self.scope_for_path(path) if path is not None else "unknown"

    def find_all_by_stable_id(self, short: str) -> list[Candidate]:
        overlaid = [
            Candidate(aid, rec.path, "engagement")
            for aid, rec in {**self._entities, **self._diagrams, **self._documents}.items()
            if stable_id(aid) == short
        ]
        return overlaid + [
            replace(c, path=self._staged_path_for_live(c.path))
            for c in self._live.find_all_by_stable_id(short)
        ]


def _links_to(document: DocumentRecord, path: Path) -> bool:
    return path.resolve() in links_by_target(document)


def _diagram_refs(rec: DiagramRecord, artifact_id: str) -> bool:
    """Whether a staged diagram records `artifact_id`, under any spelling of it: matched by the key the
    live index matches a reference under (`canonical_reference_key`), which reaches both ends of a
    relation. By spelling, a relation recorded with short ends was not found from its long form."""
    wanted = canonical_reference_key(artifact_id)
    refs = [rec.extra.get(key, []) for key in ("entity-ids-used", "connection-ids-used")]
    return any(
        isinstance(group, list) and any(canonical_reference_key(str(item)) == wanted for item in group)
        for group in refs
    )
