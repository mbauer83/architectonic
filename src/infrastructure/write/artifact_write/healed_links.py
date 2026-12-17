"""What a move says of the links it healed.

Moving a document or a diagram to another group rewrites every link to it, in every file that cites it
(`rewrite_document_links_for_moved_artifact`). That is maintenance and is complete: a link in a file the
mover cannot read follows the move as well. What the move *answers* is another matter. A file's name is its
artifact's id, slug included, so naming every healed file told a writer of one space which documents of
another cite their work.

So a healed file is named only where its mover may read the artifact it belongs to, and the others are not
mentioned at all — not even counted, since a count still says that something they cannot read cites the
artifact. Which artifacts the mover reads is the store's to say, read through the mover's scope; it is asked
of the store's own records, by path, so that no second reading of a file's frontmatter or id is made here.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from src.application.artifacts.visibility import reader_scope

from ._artifact_deduplication import repository_apart_from_this_write


def said_of_healed_links(healed: Iterable[Path], repo_root: Path) -> list[str]:
    """What a move answers of the files under `repo_root` whose links to it were rewritten: each one its
    mover reads, by name; nothing of the rest. Asked outside `maintaining()`, which reads as the system."""
    return [f"Updated document link in {path.name}" for path in _readable_to_the_mover(healed, repo_root)]


def _readable_to_the_mover(healed: Iterable[Path], repo_root: Path) -> list[Path]:
    paths = sorted(set(healed))
    scope = reader_scope()
    if not paths or scope.is_unrestricted:
        return paths
    held = repository_apart_from_this_write(repo_root)
    seen = held.read_as(scope)
    readable = {
        where
        for record in (*seen.list_documents(), *seen.list_diagrams())
        if (where := _within(record.path, held.repo_roots)) is not None
    }
    return [path for path in paths if _within(path, [repo_root]) in readable]


def _within(path: Path, roots: Iterable[Path]) -> str | None:
    """`path` relative to whichever of `roots` holds it, by spelling — a stage and the live repository it
    overlays hold the same file at the same relative path — or None where none does."""
    for root in roots:
        try:
            return path.absolute().relative_to(root.absolute()).as_posix()
        except ValueError:
            continue
    return None
