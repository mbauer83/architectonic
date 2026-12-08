"""Which code may mark what it reports as maintenance, and so take it out of the writer's scope. [4.6, I-20]

A write is held to the spaces its writer may write, on the files it changes. Some of those files the
writer did not change: the product rewrote them to keep the model consistent — the relations that name a
renamed entity, the documents that link to a moved one. Those are reported inside `maintaining()` and
are not held to the writer's scope.

That makes `maintaining()` the one way a change outside a writer's space is published without being
asked about, so the places that open it are a list, each with what it maintains. A new write path cannot
put its own change beyond the guard by opening the block: it fails here first.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
_OWNER = "infrastructure/write/artifact_write/single_write.py"
_OPENED = re.compile(r"\bwith maintaining\(\)")

#: module → (blocks, what is rewritten there, and for which change).
MAINTAINS: dict[str, tuple[int, str]] = {
    "infrastructure/write/artifact_write/entity_edit.py":
        (1, "the relations, diagrams and document links that name a renamed or moved entity"),
    "infrastructure/write/artifact_write/_diagram_group_move.py":
        (1, "the document links to a moved diagram's source and pictures"),
    "infrastructure/write/artifact_write/_document_group_move.py":
        (1, "the document links to a moved document"),
    "infrastructure/write/artifact_write/global_artifact_reference.py":
        (1, "the reference that stands for an enterprise artifact a write here named"),
    "infrastructure/write/artifact_write/connection_delete.py":
        (1, "the diagrams that drew a relation deleted from the model, reconciled without it"),
    "infrastructure/write/artifact_write/hidden_dependents.py":
        (2, "the relations into a deleted entity, and the diagrams that drew it, that its deleter cannot read"),
}


def _opening() -> dict[str, int]:
    found: dict[str, int] = {}
    for module in SRC.rglob("*.py"):
        relative = str(module.relative_to(SRC))
        count = len(_OPENED.findall(module.read_text(encoding="utf-8")))
        if count and relative != _OWNER:
            found[relative] = count
    return found


def test_only_the_registered_places_mark_maintenance() -> None:
    assert _opening() == {module: blocks for module, (blocks, _) in MAINTAINS.items()}


def test_every_entry_says_what_it_maintains() -> None:
    assert all(what.strip() for _, what in MAINTAINS.values())


def test_the_mark_is_imported_only_where_it_is_opened() -> None:
    """A name imported and not opened is a block waiting to be written without anyone reading this list."""
    importing = sorted(
        str(module.relative_to(SRC)) for module in SRC.rglob("*.py")
        if re.search(r"import[^\n]*\bmaintaining\b|^\s+maintaining,$", module.read_text(encoding="utf-8"), re.MULTILINE)
        and str(module.relative_to(SRC)) != _OWNER
    )

    assert importing == sorted(MAINTAINS)
