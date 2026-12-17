"""Code that draws, previews or answers a request reaches the unscoped index only where this register says why.

The index factories (`shared_artifact_index` and the three beside it) answer for the whole repository. A
diagram type that read them drew another space's element under its name, whoever the drawing was for — the
C4 resolver, the sequence lifelines — and a preview, a context read, the icon preview and a binding proposal
did the same around it. What a reader may see is decided in one place (`ScopedStore`); the way to it from the
index is `shared_artifact_index_as_read`, which reads as the unit of work's reader (`reader_scope`).

So, statically: under `src/diagram_types/` no module imports an unscoped factory at all — a diagram type
always draws for someone. In the request-serving layers below, each module that does is listed with the
reason its read is the system's own. The register only shrinks: an entry whose module no longer imports
what it records fails until it is removed or lowered. The write path (`infrastructure/write`) is not walked
here: it reads the whole repository on purpose and states, per write, what is looked up as the writer reads
(`single_write.as_the_writer_reads`), which the access walks test by behaviour.

The rule is an import rule, so it sees a factory reached and not what is done with it: a listed module may
still misuse its read. What it does stop is a new module, or a diagram type, reaching the whole repository
without anyone saying why.
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
_UNSCOPED = frozenset({"shared_artifact_index", "combined_artifact_index", "mutable_artifact_index",
                       "held_artifact_index"})
_DRAWING = ("diagram_types",)
_SERVING = (
    "infrastructure/rest", "infrastructure/mcp", "infrastructure/picture_reading", "infrastructure/rendering",
    "infrastructure/icons", "infrastructure/candidates", "infrastructure/enterprise_review",
)

#: module → (how many unscoped factory names it imports, why its read is the system's own).
_REGISTER: dict[str, tuple[int, str]] = {
    "infrastructure/rest/routers/state.py": (4, (
        "The write path's registry (`get_write_deps`, `enterprise_write_deps`): a write is verified against the "
        "whole repository, and what it names is looked up as its writer reads (`single_write`).")),
    "infrastructure/rest/routers/promote.py": (2, (
        "Promotion to the enterprise tier plans over both tiers whole; the operation is refused by the decision "
        "to a role confined to a space.")),
    "infrastructure/mcp/artifact_mcp/context.py": (2, (
        "Builds the whole repository that `repo_cached` reads as the caller (`read_as(reader_scope())`), the "
        "write registry, and keeps the index current after a write.")),
    "infrastructure/mcp/artifact_mcp/_diagram_binding_modes.py": (2, (
        "Finds the file of a diagram the tool decision has already admitted; refresh-derivation is evaluated "
        "over the whole model on purpose and answered only where the refresher reads all it reaches "
        "(`refresher_reach.answered_to`).")),
    "infrastructure/mcp/artifact_mcp/admin_tools.py": (1, (
        "The administrator's reindex; refused by the decision to a role confined to a space.")),
    "infrastructure/mcp/artifact_mcp/bulk/common.py": (2, (
        "A batch's stage over the live repository and the index kept current with it: the write path.")),
    "infrastructure/mcp/artifact_mcp/bulk/staged_state.py": (1, "A batch's stage over the live repository."),
    "infrastructure/candidates/service.py": (1, (
        "Reads the index through the principal's scope itself (`read_through(…, reader_scope())`, "
        "`ArtifactRepository(…, scope=reader_scope())`).")),
    "infrastructure/rendering/stated_aliases.py": (1, (
        "The alias each record declares, to join a body already drawn to its instances: it names no element "
        "to anyone, and a stage is joined through its own store.")),
    "infrastructure/enterprise_review/review_side.py": (1, (
        "An enterprise commit read in a worktree of its own, for a review of the enterprise tier.")),
    "infrastructure/enterprise_review/change_notice_store.py": (1, (
        "What awaits take-back, for a command given two directories: the system's own reading.")),
}


def _unscoped_imports(path: Path) -> int:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return sum(
        alias.name in _UNSCOPED
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None and "artifact_index" in node.module
        for alias in node.names
    )


def _census(directories: tuple[str, ...]) -> Counter[str]:
    return Counter({
        path.relative_to(_SRC).as_posix(): found
        for directory in directories
        for path in sorted((_SRC / directory).rglob("*.py"))
        if (found := _unscoped_imports(path))
    })


def test_no_diagram_type_reaches_the_unscoped_index() -> None:
    assert _census(_DRAWING) == Counter(), "read as whoever the drawing is for: shared_artifact_index_as_read"


def test_request_serving_code_reaches_it_only_where_the_register_says_why() -> None:
    found = _census(_SERVING)
    registered = Counter({module: count for module, (count, _why) in _REGISTER.items()})

    assert sorted(set(found) - set(registered)) == [], "a new reach of the whole index: read as the reader, or say why"
    assert found == registered, "the register only shrinks: lower or remove the entry"


def test_every_entry_says_why() -> None:
    assert all(why.strip() for _count, why in _REGISTER.values())


def test_the_census_sees_an_unscoped_import(tmp_path: Path) -> None:
    """So that an empty census is a finding and not a reader that sees nothing."""
    module = tmp_path / "draws.py"
    module.write_text(
        "def draw(root):\n"
        "    from src.infrastructure.artifact_index import shared_artifact_index, shared_artifact_index_as_read\n"
        "    return shared_artifact_index([root])\n",
        encoding="utf-8",
    )

    assert _unscoped_imports(module) == 1
