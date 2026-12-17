"""What a move says of the files whose links it healed is decided as its mover reads the repository.

The system's own move — no reader bound: the command line, startup, `auth.mode` off — names every file, as it
always did. A mover whose scope is narrower is told only of the documents and diagrams the store lets them
read; a healed file the store does not list for them is not named, nor counted.
"""

from __future__ import annotations

from pathlib import Path

from src.application.artifacts.visibility import Readable, VisibilityScope, reading_with
from src.infrastructure.write.artifact_write.healed_links import said_of_healed_links
from tests.support.scoped_corpus import CROSSING_VIEW, OPEN_DOC, OPEN_VIEW, SHUT_DOC, SHUT_VIEW, two_group_repository

_OF_OPEN = VisibilityScope.of([
    Readable("engagement", kind, frozenset({"open"})) for kind in ("entity", "connection", "diagram", "document")
])


def _healed(root: Path) -> list[Path]:
    return [
        root / "docs" / "standard" / "closed" / f"{SHUT_DOC}.md",
        root / "docs" / "standard" / "open" / f"{OPEN_DOC}.md",
        root / "diagram-catalog" / "diagrams" / "open" / f"{OPEN_VIEW}.puml",
        root / "diagram-catalog" / "diagrams" / "open" / f"{CROSSING_VIEW}.puml",
        root / "diagram-catalog" / "diagrams" / "closed" / f"{SHUT_VIEW}.puml",
    ]


def test_the_systems_own_move_names_every_healed_file(tmp_path: Path) -> None:
    root = two_group_repository(tmp_path)

    said = said_of_healed_links(_healed(root), root)

    assert said == [f"Updated document link in {path.name}" for path in sorted(_healed(root))]


def test_a_restricted_mover_is_told_only_of_what_the_store_lets_them_read(tmp_path: Path) -> None:
    """The diagram filed in her collection that draws an element of the other space is hidden from her by the
    store, not by where it lies: it is not named either."""
    root = two_group_repository(tmp_path)

    with reading_with(lambda: _OF_OPEN):
        said = said_of_healed_links(_healed(root), root)

    assert said == [f"Updated document link in {OPEN_VIEW}.puml", f"Updated document link in {OPEN_DOC}.md"]


def test_a_healed_file_the_store_does_not_hold_is_not_named_to_a_restricted_mover(tmp_path: Path) -> None:
    root = two_group_repository(tmp_path)
    unlisted = root / "docs" / "standard" / "open" / "STD@1000000233.Unlisted.widget-unlisted.md"

    with reading_with(lambda: _OF_OPEN):
        said = said_of_healed_links([unlisted], root)

    assert said == []
