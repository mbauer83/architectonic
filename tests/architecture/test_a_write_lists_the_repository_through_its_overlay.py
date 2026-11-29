"""A write operation that lists a directory of its repository lists it through the overlay.

A write runs against a staging copy of the repository that holds only what the write has touched.
Listing a directory there directly — `rglob`, `glob`, `iterdir` — answers "nothing": an edit found no
document to act on, a rename left its referrers naming the old id, a table row was refused as naming no
stored candidate. Each was found by a failing test far from the cause, after the operation had been put
on the transaction path.

`overlay_paths` lists a directory as the repository would, staged changes over live content, and a read
of what surrounds a single write asks the live repository it overlays (`live_root_of_a_single_write`,
`repository_apart_from_this_write`). So a direct listing in the write package is either one of those
owners, or an operation on the whole engagement that does not run in a stage, or a known place still to
move — and the register below says which. It only shrinks: a new direct listing, or one more in a file
that has some, fails here and is answered by using the overlay.
"""

from __future__ import annotations

import re
from pathlib import Path

WRITE_PACKAGE = Path(__file__).resolve().parents[2] / "src" / "infrastructure" / "write" / "artifact_write"
_DIRECT_LISTING = re.compile(r"\.(rglob|glob|iterdir)\(|\bos\.(listdir|scandir|walk)\(")

#: file → (direct listings, why they are not the overlay's). Shrink-only.
LISTS_DIRECTLY: dict[str, tuple[int, str]] = {
    "staged_workspace.py": (5, "the overlay itself, and the staging of the configuration and the skeleton"),
    "batch_transaction.py": (1, "derives a manifest by comparing the staged tree with the live one"),
    "m4_transaction.py": (1, "recovery lists the transactions directory, which is never staged"),
    "verify.py": (1, "mirrors the docs tree of the repository apart from the write into the sandbox"),
    "_group_fs.py": (2, "group operations: whole-engagement, not staged (git mv, groups.yaml)"),
    "group_ops.py": (1, "group operations: whole-engagement, not staged"),
    "cascade_delete.py": (4, "deleting a project collection: whole-engagement, its own backup and rollback"),
    "cleanup_broken_refs.py": (1, "repair of broken references: whole-engagement, not staged"),
    "_promote_file_ops.py": (2, "promotion to the enterprise repository: whole-engagement, not staged"),
    "_entity_edit_support.py": (1, "counts a rename's referrers for the dry run, which stages nothing"),
    "_entity_rename.py": (1, "`rename_entity_identity`, reached by no write today; to be removed"),
    "diagram_delete.py": (1, "TO MOVE: a diagram is located by listing; diagram writes are not staged yet"),
    "_matrix_content.py": (2, "TO MOVE: matrix content lists the diagrams directory; not staged yet"),
}


def _direct_listings() -> dict[str, int]:
    found: dict[str, int] = {}
    for module in sorted(WRITE_PACKAGE.glob("*.py")):
        count = len(_DIRECT_LISTING.findall(module.read_text(encoding="utf-8")))
        if count:
            found[module.name] = count
    return found


def test_no_write_module_lists_a_directory_directly_beyond_the_register() -> None:
    over = {
        name: count for name, count in _direct_listings().items()
        if count > LISTS_DIRECTLY.get(name, (0, ""))[0]
    }

    assert over == {}, (
        f"{over}: list through `overlay_paths`, or ask the repository apart from the write — a staging "
        "tree holds only what the write has touched"
    )


def test_the_register_only_names_what_is_still_there() -> None:
    found = _direct_listings()
    stale = {
        name: allowed for name, (allowed, _) in LISTS_DIRECTLY.items() if found.get(name, 0) < allowed
    }

    assert stale == {}, f"lower or remove these entries; the listings are gone: {stale}"


def test_every_entry_says_why() -> None:
    assert all(why.strip() for _, why in LISTS_DIRECTLY.values())
