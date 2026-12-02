"""What each file is linked from: every indexed document's links, by the file each addresses.

Kept so that "which documents link to this entity" is a lookup. It was a reading of every document per question
— ~12 ms alone on this project's own repository, ~3 s each when the graph view asked 27 at once.

Keyed by the file a link addresses, because that is what a link states and all it states. Which entity sits at
that file, and which element that entity stands for where it is a promoted element's proxy, are questions about
other files: they are asked when the index is read, where every tier is present. A document's entry therefore
changes only when that document does, and a link written before its target existed is found once the target is
created, with no document re-read.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from src.application.document_links import DocumentEntityReference, links_by_target
from src.domain.ontology_representation.artifact_types import DocumentRecord


@dataclass
class DocumentLinkIndex:
    by_target: dict[Path, dict[str, tuple[DocumentEntityReference, ...]]] = field(default_factory=dict)
    """file a link addresses → document id → that document's links to it, in the order they are written."""
    targets_by_document: dict[str, frozenset[Path]] = field(default_factory=dict)
    """document id → every file it links to, so a document is unindexed by its id alone."""

    def index(self, document: DocumentRecord) -> None:
        """Record *document*'s links, replacing whatever it linked to before."""
        self.unindex(document.artifact_id)
        links = links_by_target(document)
        self.targets_by_document[document.artifact_id] = frozenset(links)
        for target, rows in links.items():
            self.by_target.setdefault(target, {})[document.artifact_id] = rows

    def unindex(self, document_id: str) -> None:
        for target in self.targets_by_document.pop(document_id, frozenset()):
            linking = self.by_target.get(target)
            if linking is None:
                continue
            linking.pop(document_id, None)
            if not linking:
                del self.by_target[target]

    def rebuild(self, documents: Iterable[DocumentRecord]) -> None:
        self.clear()
        for document in documents:
            self.index(document)

    def clear(self) -> None:
        self.by_target.clear()
        self.targets_by_document.clear()

    def links_to(self, target: Path) -> list[DocumentEntityReference]:
        """Every indexed link addressing *target* (resolved), by document id and then as written."""
        linking = self.by_target.get(target, {})
        return [row for document_id in sorted(linking) for row in linking[document_id]]
