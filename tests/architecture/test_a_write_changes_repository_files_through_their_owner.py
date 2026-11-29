"""An operation of the write package changes the repository's files through their owner, not directly.

A writer confined to a space is judged on everything a write changes, where its transaction is
published. That holds only if every change is made in a transaction's stage — and what holds *that* is
`repository_files`: its functions refuse a confined writer's change to a file that is not in a stage.
A write made with `Path.write_text` or `os.rename` directly passes no such check, and one made in place
by an operation later opened to a confined writer would be a change nobody judged.

So a direct change of a file anywhere in the write package is either one of the owners — the
transaction, which publishes; the staging tree; `repository_files` itself — or a write of something that
is not the repository, or an operation on the whole engagement that no confined writer reaches, and the
register below says which, with the count. It only shrinks. Read from the syntax tree, so that a
`text.replace(…)` is not mistaken for a file being replaced and a comment naming `unlink` is not either.
"""

from __future__ import annotations

import ast
from pathlib import Path

WRITE_PACKAGE = Path(__file__).resolve().parents[2] / "src" / "infrastructure" / "write"

_METHODS = frozenset({"write_text", "write_bytes", "unlink", "rmdir", "rename", "symlink_to", "touch"})
_FUNCTIONS = frozenset({
    ("os", "rename"), ("os", "replace"), ("os", "remove"), ("os", "unlink"), ("os", "symlink"),
    ("shutil", "move"), ("shutil", "copy"), ("shutil", "copy2"), ("shutil", "copyfile"),
    ("shutil", "copytree"), ("shutil", "rmtree"),
})

_ADMINISTERS = "administration of the enterprise repository: `administer`, never placed in a space"
_NOT_REACHED = "an operation on the whole engagement; the decision refuses it to a role in a space"

#: module → (direct changes, why they do not go through `repository_files`). Shrink-only.
CHANGES_FILES_DIRECTLY: dict[str, tuple[int, str]] = {
    "artifact_write/repository_files.py": (4, "the owner: the calls the others make"),
    "artifact_write/m4_transaction.py": (7, "the transaction: its log, its publication, its recovery"),
    "artifact_write/one_file_publication.py": (1, "publication of a one-file transaction"),
    "artifact_write/batch_transaction.py": (1, "removes a transaction's own staging directory"),
    "artifact_write/file_transaction.py": (1, "writes a transaction's staged files before it is published"),
    "artifact_write/staged_workspace.py": (1, "the staging tree: copies a live file into it"),
    "artifact_write/verify.py": (4, "the verification sandbox, a temporary directory outside the repository"),
    "artifact_write/_entity_rename.py": (1, "`rename_entity_identity`, reached by no write today; to be removed"),
    "artifact_write/_group_fs.py": (2, f"group operations — {_NOT_REACHED}"),
    "artifact_write/cascade_delete.py": (1, f"deleting a project collection — {_NOT_REACHED}"),
    "artifact_write/_cascade_helpers.py": (3, f"deleting a project collection — {_NOT_REACHED}"),
    "artifact_write/cleanup_broken_refs.py": (4, f"repair of broken references — {_NOT_REACHED}"),
    "artifact_write/_promote_file_ops.py": (9, f"promotion to the enterprise repository — {_NOT_REACHED}"),
    "artifact_write/_promote_conflicts.py": (3, f"promotion — {_NOT_REACHED}"),
    "artifact_write/_promote_groups.py": (1, f"promotion — {_NOT_REACHED}"),
    "artifact_write/promote_execute.py": (2, f"promotion — {_NOT_REACHED}"),
    "artifact_write/_admin_commit.py": (3, _ADMINISTERS),
    "artifact_write/admin_connection_ops.py": (2, _ADMINISTERS),
    "artifact_write/change_materialization.py": (4, f"applying a recorded enterprise change — {_NOT_REACHED}"),
    "artifact_write/proposal_lifecycle.py": (1, f"the lifecycle of a recorded change — {_NOT_REACHED}"),
    "write_journal_file.py": (2, "the write journal: declared runtime state, never repository content"),
}


def _opens_for_writing(call: ast.Call) -> bool:
    mode = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "mode"), None)
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and bool(set(mode.value) & set("wax+"))


def _direct_changes(source: str) -> int:
    count = 0
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        called = node.func
        if isinstance(called, ast.Name):
            count += called.id == "open" and _opens_for_writing(node)
        elif isinstance(called, ast.Attribute):
            of_a_module = isinstance(called.value, ast.Name) and called.value.id in ("os", "shutil")
            if of_a_module:
                count += (called.value.id, called.attr) in _FUNCTIONS  # type: ignore[attr-defined]
            else:
                count += called.attr in _METHODS
    return count


def _found() -> dict[str, int]:
    found = {}
    for module in sorted(WRITE_PACKAGE.rglob("*.py")):
        if count := _direct_changes(module.read_text(encoding="utf-8")):
            found[str(module.relative_to(WRITE_PACKAGE))] = count
    return found


def test_no_module_changes_a_file_directly_beyond_the_register() -> None:
    over = {
        name: count for name, count in _found().items() if count > CHANGES_FILES_DIRECTLY.get(name, (0, ""))[0]
    }

    assert over == {}, (
        f"{over}: change the repository's files through `artifact_write.repository_files` — a direct "
        "change is one a writer confined to a space could make without it being judged"
    )


def test_the_register_only_names_what_is_still_there() -> None:
    found = _found()
    stale = {name: allowed for name, (allowed, _) in CHANGES_FILES_DIRECTLY.items() if found.get(name, 0) < allowed}

    assert stale == {}, f"lower or remove these entries; the direct changes are gone: {stale}"


def test_every_entry_says_why() -> None:
    assert all(why.strip() for _, why in CHANGES_FILES_DIRECTLY.values())


def test_the_scan_tells_a_file_being_replaced_from_a_text_being_replaced() -> None:
    assert _direct_changes("text.replace('a', 'b')\nname = 'unlink'\n# path.unlink()\n") == 0
    assert _direct_changes("import os\nos.replace(a, b)\npath.unlink()\nopen(p, 'w')\nopen(p)\n") == 3
