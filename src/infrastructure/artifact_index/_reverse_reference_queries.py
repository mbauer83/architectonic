from __future__ import annotations

from typing import Any, cast

from src.application.document_links import DocumentEntityReference
from src.domain.artifact_id import canonical_reference_key
from src.domain.ontology_representation.artifact_types import (
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
    ScratchpadRecord,
)

_EntityIds = list[str] | set[str] | frozenset[str]


class _ReverseReferenceQueries:
    def diagrams_referencing_artifact(self, artifact_id: str) -> list[DiagramRecord]:
        owner = cast(Any, self)
        owner._ensure_loaded()
        with owner._lock.reading():
            refs = owner._mem.diagrams_by_reference.get(canonical_reference_key(artifact_id), set())
            return sorted((r for did in refs if (r := owner._mem.diagrams.get(did))), key=lambda r: r.artifact_id)

    def scratchpads_referencing_artifact(self, artifact_id: str) -> list[ScratchpadRecord]:
        """Scratchpads whose notes point at this artifact.

        A lookup, like the diagram half and unlike the document one: a note's reference is a recorded
        `model_ref`, not a link in prose, so the index keeps the reverse map and there is nothing to
        read out of the pads at query time.
        """
        owner = cast(Any, self)
        owner._ensure_loaded()
        with owner._lock.reading():
            refs = owner._mem.scratchpads_by_reference.get(canonical_reference_key(artifact_id), set())
            return sorted(
                (r for pid in refs if (r := owner._mem.scratchpads.get(pid))), key=lambda r: r.artifact_id
            )

    def grf_references_to_entity(self, artifact_id: str) -> list[EntityRecord]:
        owner = cast(Any, self)
        owner._ensure_loaded()
        with owner._lock.reading():
            refs = owner._mem.grf_targets_by_entity.get(artifact_id, set())
            return sorted((r for eid in refs if (r := owner._mem.entities.get(eid))), key=lambda r: r.artifact_id)

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """The links this repository's documents make to *entity*'s file, from the index's link map.

        By the record, not the id: the file is what a link addresses, and an entity of the other tier is linked
        to by this tier's documents as surely as one of its own.
        """
        owner = cast(Any, self)
        owner._ensure_loaded()
        target = entity.path.resolve()
        with owner._lock.reading():
            return owner._mem.document_links.links_to(target)

    def documents_referencing_entity(self, artifact_id: str) -> list[DocumentRecord]:
        """Documents linking to this entity's file: a lookup in the same link map as the entity read."""
        owner = cast(Any, self)
        owner._ensure_loaded()
        with owner._lock.reading():
            entity = owner._mem.entity(artifact_id)
        if entity is None:
            return []
        linking = {row.document_id for row in self.document_links_to_entity(entity)}
        with owner._lock.reading():
            return [found for document_id in sorted(linking) if (found := owner._mem.documents.get(document_id))]
