"""The open reviews of the enterprise repository, read on both sides of each branch.

Each side is read through a worktree and the ordinary index, as upstream is read for a change's
integration (`upstream_artifacts`): the real parsers and records, no second reading of an artifact at a
ref. Which artifact a changed path is, is asked of that index by the paths its records are stored at; a
relations file stands for the entity whose relations it holds.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from src.application.modeling.enterprise_review import OpenReview, ReviewedRecord, reviewed_change
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.git.git_repository_state import UPSTREAM_REF
from src.infrastructure.git.review_branches import ReviewBranch, open_review_branches
from src.infrastructure.write.artifact_write.rebase_rehearsal import rehearsing

#: The records of one side of a branch, by the path each is stored at, relative to the repository.
type RecordsByPath = Mapping[str, ReviewedRecord]


def open_reviews(enterprise_root: Path) -> tuple[OpenReview, ...]:
    """Every open review branch of the enterprise remote, and what it changes against upstream."""
    branches = open_review_branches(enterprise_root)
    if not branches:
        return ()
    with _records_at(enterprise_root, UPSTREAM_REF) as upstream:
        return tuple(_review(enterprise_root, branch, upstream) for branch in branches)


def _review(enterprise_root: Path, branch: ReviewBranch, upstream: RecordsByPath) -> OpenReview:
    with _records_at(enterprise_root, branch.ref) as proposed:
        changes = (
            reviewed_change(upstream.get(path), proposed.get(path))
            for path in dict.fromkeys(branch.changed_paths)
        )
        unique = {change.artifact_id: change for change in changes if change is not None}
    return OpenReview(branch.name, branch.tip, tuple(sorted(unique.values(), key=lambda change: change.name)))


@contextmanager
def _records_at(enterprise_root: Path, ref: str) -> Iterator[RecordsByPath]:
    with rehearsing(enterprise_root, start_point=ref) as worktree:
        index = shared_artifact_index(worktree)
        try:
            index.refresh()
            entities = {record.artifact_id: record for record in index.list_entities()}
            records: list[tuple[Path, ReviewedRecord]] = [
                *((record.path, record) for record in entities.values()),
                *((record.path, record) for record in index.list_documents()),
                *((record.path, record) for record in index.list_diagrams()),
                *(
                    (connection.path, entities[connection.source]) for connection in index.list_connections()
                    if connection.source in entities
                ),
            ]
            yield {_relative(path, worktree): record for path, record in records}
        finally:
            index.close()


def _relative(path: Path, worktree: Path) -> str:
    try:
        return path.resolve().relative_to(worktree.resolve()).as_posix()
    except ValueError:
        return path.as_posix()
