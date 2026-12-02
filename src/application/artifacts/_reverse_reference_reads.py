"""The repository facade's reverse-reference reads: what refers to an artifact, from the index's reverse maps.

Delegated, all three, rather than answered by listing every diagram, pad or document and reading each one's
references: the store keeps a reverse map for each question, and the facade had no way through to the first
two until it was given one. The document half read every document per entity read until the index kept their
links (~12 ms alone, ~3 s each with the graph view's 27 at once).
"""

from __future__ import annotations

from src.application.document_links import DocumentEntityReference
from src.application.ports import ReadableArtifactStore
from src.domain.ontology_representation.artifact_types import DiagramRecord, EntityRecord, ScratchpadRecord


class ReverseReferenceReads:
    _store: ReadableArtifactStore

    def diagrams_referencing_artifact(self, artifact_id: str) -> list[DiagramRecord]:
        """Every diagram that draws this artifact. The verifier's registry has delegated it all along, which is
        how the delete path can tell you which diagrams block a deletion."""
        return self._store.diagrams_referencing_artifact(artifact_id)

    def scratchpads_referencing_artifact(self, artifact_id: str) -> list[ScratchpadRecord]:
        """Every scratchpad whose notes point at this artifact."""
        return self._store.scratchpads_referencing_artifact(artifact_id)

    def document_links_to_entity(self, entity: EntityRecord) -> list[DocumentEntityReference]:
        """Every link a document makes to this entity, and where in the document it sits."""
        return self._store.document_links_to_entity(entity)
