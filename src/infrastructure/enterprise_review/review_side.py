"""One side of a review branch — where it forked, its tip, or `main` now — read as the artifacts it holds.

Read through a worktree and the ordinary index, as upstream is read for a change's integration
(`upstream_artifacts`): the real parsers and records, no second reading of an artifact at a ref. Whole-file
sameness is the git blob id, which costs nothing and needs no reader; a relation, which shares its file with
others, is the same when the index's parsed record of it is.

What an artifact refers to is asked of the readers that own each reference: a relation's ends and
associations from its record, a diagram's drawn elements from what it records (`recorded_reference_keys`), a
document's links from `links_by_target`, an element's address-valued attributes from `element_attribute_links`.
What refers *to* an artifact is asked of the index's reverse reads.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from src.application.artifacts.attribute_links import element_attribute_links
from src.application.document_links import links_by_target
from src.application.modeling.enterprise_review import ReviewedRecord
from src.application.modeling.review_units import ChangeKey
from src.application.ports import ReadableArtifactStore
from src.application.repo_path_helpers import rendered_path_for
from src.domain.artifact_id import canonical_reference_key
from src.domain.diagrams.recorded_references import recorded_reference_keys
from src.domain.ontology_representation.artifact_types import (
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
)
from src.domain.repository.repo_layout import RENDERED_SUFFIXES
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.git._git_command import run_repo_git
from src.infrastructure.write.artifact_write.rebase_rehearsal import rehearsing

type SideRecord = ReviewedRecord | ConnectionRecord


@dataclass(frozen=True, slots=True)
class SideArtifact:
    """One artifact as one side holds it: what it is, what it is called, and where it sits."""

    key: ChangeKey
    name: str
    digest: str
    paths: tuple[str, ...]
    record: SideRecord | None


class ReviewSide:
    """The artifacts one commit holds, read in a worktree checked out at it."""

    def __init__(self, worktree: Path, index: ReadableArtifactStore, blobs: dict[str, str]) -> None:
        self.worktree = worktree
        self._index = index
        self.blobs = blobs

    @cached_property
    def _artifacts(self) -> dict[ChangeKey, SideArtifact]:
        found = [
            *(self._whole_file(ChangeKey("entity", r.artifact_id), r.name, r, (self._relative(r.path),))
              for r in self._index.list_entities() if r.host_diagram_id is None),
            *(self._whole_file(ChangeKey("document", r.artifact_id), r.title, r, (self._relative(r.path),))
              for r in self._index.list_documents()),
            *(self._whole_file(ChangeKey("diagram", r.artifact_id), r.name, r, self._diagram_paths(r))
              for r in self._index.list_diagrams()),
            *(self._whole_file(ChangeKey("icon", r.artifact_id), r.metadata.name, None, (self._relative(r.path),))
              for r in self._index.list_icons()),
            *(self._relation(r) for r in self._index.list_connections()),
        ]
        return {artifact.key: artifact for artifact in found}

    @cached_property
    def _by_path(self) -> dict[str, tuple[ChangeKey, ...]]:
        claimed: dict[str, list[ChangeKey]] = {}
        for artifact in self._artifacts.values():
            for path in artifact.paths:
                claimed.setdefault(path, []).append(artifact.key)
        return {path: tuple(keys) for path, keys in claimed.items()}

    def keys_at(self, path: str) -> tuple[ChangeKey, ...]:
        """The artifacts stored at `path` on this side: several where the path is a relations file."""
        return self._by_path.get(path, ())

    def artifact(self, key: ChangeKey) -> SideArtifact | None:
        if key.kind == "file":
            blob = self.blobs.get(key.artifact_id)
            return SideArtifact(key, key.artifact_id, blob, (key.artifact_id,), None) if blob else None
        return self._artifacts.get(key)

    @cached_property
    def _by_reference_key(self) -> dict[str, ChangeKey]:
        return {canonical_reference_key(key.artifact_id): key for key in self._artifacts if key.kind != "file"}

    def by_reference(self, reference: str) -> ChangeKey | None:
        """The artifact an id names, in whichever spelling it is written."""
        return self._by_reference_key.get(canonical_reference_key(reference))

    def references_of(self, key: ChangeKey) -> frozenset[ChangeKey]:
        """The artifacts on this side that `key`'s artifact here refers to."""
        artifact = self._artifacts.get(key)
        record = artifact.record if artifact is not None else None
        named: list[str] = []
        match record:
            case ConnectionRecord():
                named = [record.source, record.target, *record.associated_entities]
            case DiagramRecord():
                named = sorted(recorded_reference_keys(record.extra))
            case EntityRecord():
                named = [link.artifact_id for link in element_attribute_links(
                    record, self.worktree, process_runtime_catalogs(),
                ) if link.artifact_id]
            case DocumentRecord():
                return frozenset(found for path in links_by_target(record) for found in self._at_absolute(path))
            case _:
                pass
        return frozenset(found for one in named if (found := self.by_reference(one)) is not None and found != key)

    def referrers_of(self, key: ChangeKey) -> frozenset[ChangeKey]:
        """The artifacts on this side that refer to `key`'s artifact: diagrams drawing it, documents linking to it,
        relations from or to it."""
        drawing = self._index.diagrams_referencing_artifact(key.artifact_id)
        diagrams = {ChangeKey("diagram", d.artifact_id) for d in drawing}
        entity = self._index.get_entity(key.artifact_id) if key.kind == "entity" else None
        documents = {
            ChangeKey("document", link.document_id) for link in self._index.document_links_to_entity(entity)
        } if entity is not None else set()
        relations = {
            ChangeKey("relation", c.artifact_id) for c in self._index.find_connections_for(key.artifact_id)
        } if key.kind == "entity" else set()
        return frozenset((diagrams | documents | relations) - {key})

    def _at_absolute(self, path: Path) -> tuple[ChangeKey, ...]:
        return self.keys_at(self._relative(path))

    def _whole_file(self, key: ChangeKey, name: str, record: SideRecord | None, paths: tuple[str, ...]) -> SideArtifact:
        stated = tuple(path for path in paths if path in self.blobs)
        return SideArtifact(key, name, _digest(*(f"{path}\0{self.blobs[path]}" for path in stated)), stated, record)

    def _diagram_paths(self, record: DiagramRecord) -> tuple[str, ...]:
        rendered = (rendered_path_for(record.path, self.worktree, suffix) for suffix in RENDERED_SUFFIXES)
        return (self._relative(record.path), *(self._relative(path) for path in rendered))

    def _relation(self, record: ConnectionRecord) -> SideArtifact:
        stated = (
            record.conn_type, record.source, record.target, record.src_multiplicity, record.tgt_multiplicity,
            "\0".join(record.associated_entities), record.content_text.strip(),
            repr(sorted((str(k), repr(v)) for k, v in record.attributes.items())), "\0".join(record.specializations),
        )
        name = f"{self._name_of(record.source)} → {self._name_of(record.target)}"
        return SideArtifact(
            ChangeKey("relation", record.artifact_id), name, _digest(*stated), (self._relative(record.path),), record,
        )

    def _name_of(self, entity_id: str) -> str:
        entity = self._index.get_entity(entity_id)
        return entity.name if entity is not None else entity_id

    def _relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.worktree.resolve()).as_posix()
        except ValueError:
            return path.as_posix()


def _digest(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


@contextmanager
def side_at(enterprise_root: Path, commit: str) -> Iterator[ReviewSide]:
    """The artifacts `commit` holds, read through a worktree checked out at it and removed afterwards."""
    with rehearsing(enterprise_root, start_point=commit) as worktree:
        index = shared_artifact_index(worktree)
        try:
            index.refresh()
            yield ReviewSide(worktree, index, blobs_at(enterprise_root, commit))
        finally:
            index.close()


def blobs_at(enterprise_root: Path, commit: str) -> dict[str, str]:
    """Every file `commit` holds, by path, as the blob id git stores it under."""
    rc, out, _ = run_repo_git(enterprise_root, "ls-tree", "-r", "-z", "--full-tree", commit)
    if rc != 0:
        return {}
    entries = (entry.split("\t", 1) for entry in out.split("\0") if "\t" in entry)
    return {path: head.split()[2] for head, path in entries if head.split()[1] == "blob"}
