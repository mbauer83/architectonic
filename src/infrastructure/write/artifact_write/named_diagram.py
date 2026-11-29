"""The diagram a write names, found as its writer reads.

A diagram is found by where it conventionally lies, or through the registry an operation holds — and
neither says whether the writer may read it. The place does not: a diagram in the writer's own collection
that draws another space's entity is not theirs, and one filed in no collection is in no space. The
registry does not either, where the operation looks it up before its write begins. Every operation that
edits, arranges, re-synchronises or reads a diagram in order to change it asked in its own three lines,
and each answered about a diagram its writer cannot read: its type, its revision, that it is there.

So the question is asked here, once: found as before, and then passed over — as one that does not exist
is not found — where the writer cannot read the diagram the file says it is.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.application.repo_path_helpers import resolve_diagram_source_path
from src.application.verification.artifact_verifier_parsing import parse_frontmatter_from_path
from src.infrastructure.write.artifact_write.single_write import is_unreadable_to_the_writer


def is_a_diagram_its_writer_cannot_read(repo_root: Path, path: Path) -> bool:
    """Whether the diagram file at `path` is one the writer of the write in progress cannot read. Asked by
    the id the file states, so a short or stale spelling in the request does not decide it."""
    stated = str((parse_frontmatter_from_path(path) or {}).get("artifact-id", ""))
    return bool(stated) and is_unreadable_to_the_writer(repo_root, "diagram", stated)


def diagram_a_write_names(
    repo_root: Path, artifact_id: str, find_file_by_id: Callable[[str], Path | None] | None = None,
) -> Path | None:
    """Where the diagram `artifact_id` is stored, or None where there is none its writer reads."""
    found = resolve_diagram_source_path(repo_root, artifact_id, find_file_by_id)
    if found is None or is_a_diagram_its_writer_cannot_read(repo_root, found):
        return None
    return found
