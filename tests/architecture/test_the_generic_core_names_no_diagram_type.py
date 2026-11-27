"""The generic core names no diagram type's vocabulary — the type modules state it, the core reads it.

Plan §3.4's vocabulary-leak gate (C.1: "the canvas core, the write path and MCP enforce it generically
and name no type's vocabulary"). It would have caught both leaks the plan's survey found: the generic
diagram write path stamping `2 if diagram_type == "datatype"` (§1.9-3, fixed) and the canvas menu
importing ArchiMate's glyph component (`CanvasMenu.vue`, stage 3's to move).

The vocabulary is read from the registry, never listed here: every diagram type's name, and for each
type that declares its structure, its connection types and its kinds. A kind whose name is an
ordinary word (`message`, `note`, `action`, `end`) is left out of the literal scan, because generic
code says "message" about error messages; the distinctive ones (`swimlane`, `lifeline`, `classifier`,
anything with a separator) are in.

Known leaks are a shrink-only baseline: an entry may leave and a new one may not arrive.
"""

from __future__ import annotations

import ast
import re
from functools import lru_cache
from pathlib import Path

import pytest

from src.infrastructure.app_bootstrap import build_module_registry
from tests.support.source_paths import REPO_ROOT

_PYTHON_CORE = (
    "src/domain/diagrams/structure",
    "src/application/verification/_structure_rules.py",
    "src/application/verification/_verifier_contribution_runner.py",
    "src/domain/diagrams/diagram_format_version.py",
    "src/infrastructure/write/artifact_write/diagram_edit.py",
    "src/infrastructure/write/artifact_write/diagram.py",
)
_GUI = REPO_ROOT / "tools" / "gui" / "src"
_GUI_COMPOSABLES = (
    "useCanvasEditorKeys", "useCanvasHostKeys", "useCanvasFocus", "useContentGestures", "useShapeGesture",
    "useLineGesture", "usePanGesture", "useWheelZoom", "useFittedPanZoom", "useDropFeedback", "useArrangementSession",
)
_DISTINCTIVE_PLAIN_KINDS = frozenset({"swimlane", "lifeline", "classifier"})

#: Leaks that exist and are scheduled to go, each with where it goes. Shrink-only.
_KNOWN_LEAKS: dict[str, frozenset[str]] = {
    # The matrix branch predates the structure vocabulary; a matrix is a table, not a picture, and its
    # edit is its own module. Moving the dispatch behind a type capability is stage 2's write-path work.
    "src/infrastructure/write/artifact_write/diagram_edit.py": frozenset({"matrix"}),
    # Plan §1.8: the canvas menus import ArchiMate's glyph directly; stage 3 gives the type a glyph provider.
    "tools/gui/src/ui/components/CanvasMenu.vue": frozenset({"archimate"}),
    "tools/gui/src/ui/components/CanvasElementPicker.vue": frozenset({"archimate"}),
    "tools/gui/src/ui/components/CanvasConnectTarget.vue": frozenset({"archimate"}),
    "tools/gui/src/ui/components/CanvasNestTarget.vue": frozenset({"archimate"}),
    "tools/gui/src/ui/components/CanvasElementForm.vue": frozenset({"archimate"}),
}


@lru_cache(maxsize=1)
def _vocabulary() -> tuple[frozenset[str], frozenset[str]]:
    """(the literal names, the type-family words) the core may not spell."""
    registry = build_module_registry(complete_vocabulary=True)
    modules = registry.all_diagram_types()
    names = {str(name) for name in modules}
    for module in modules.values():
        structure = module.structure
        names |= set(structure.connection_types)
        names |= {kind for kind in structure.kinds if kind in _DISTINCTIVE_PLAIN_KINDS or re.search(r"[-_]", kind)}
    families = {str(name).split("-")[0] for name in modules}
    return frozenset(names), frozenset(families)


def _python_files() -> list[Path]:
    found: list[Path] = []
    for entry in _PYTHON_CORE:
        path = REPO_ROOT / entry
        found += sorted(path.rglob("*.py")) if path.is_dir() else [path]
    return found


def _python_leaks(path: Path) -> frozenset[str]:
    names, _families = _vocabulary()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value) for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef | ast.AsyncFunctionDef)
        and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
    }
    return frozenset(
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
        and node.value in names
    )


def _gui_files() -> list[Path]:
    canvas = [p for p in (_GUI / "ui" / "components" / "canvas").glob("*") if p.suffix in (".ts", ".vue")]
    components = [p for p in (_GUI / "ui" / "components").glob("*") if p.name.lower().startswith("canvas")
                  and p.suffix in (".ts", ".vue")]
    composables = [_GUI / "ui" / "composables" / f"{name}.ts" for name in _GUI_COMPOSABLES]
    layout = list((_GUI / "domain" / "layout").glob("*.ts"))
    return sorted(p for p in (*canvas, *components, *composables, *layout) if not p.name.endswith(".test.ts"))


_IMPORT = re.compile(r"^\s*import\b[^\n]*", re.M)
_STRING = re.compile(r"""['"]([a-z0-9-]+)['"]""")


def _gui_leaks(path: Path) -> frozenset[str]:
    names, families = _vocabulary()
    text = path.read_text(encoding="utf-8")
    imported = {
        family for line in _IMPORT.findall(text) for family in families
        if re.search(rf"(?i)(?<![a-z]){re.escape(family)}", line)
    }
    spelled = {literal for literal in _STRING.findall(text) if literal in names}
    return frozenset(imported | spelled)


def _relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


@pytest.mark.parametrize("path", _python_files(), ids=_relative)
def test_the_python_core_spells_no_diagram_type_vocabulary(path: Path) -> None:
    leaks = _python_leaks(path)

    assert leaks <= _KNOWN_LEAKS.get(_relative(path), frozenset()), (
        f"{_relative(path)} names {sorted(leaks)}: state it in the type's declaration and read it from there"
    )


@pytest.mark.parametrize("path", _gui_files(), ids=_relative)
def test_the_canvas_core_spells_no_diagram_type_vocabulary(path: Path) -> None:
    leaks = _gui_leaks(path)

    assert leaks <= _KNOWN_LEAKS.get(_relative(path), frozenset()), (
        f"{_relative(path)} names {sorted(leaks)}: let the type supply it through the canvas seam"
    )


def test_a_known_leak_is_still_a_leak() -> None:
    """Shrink-only: a baseline entry whose file no longer leaks must leave the baseline."""
    stale = {
        path: sorted(expected - (_python_leaks if path.endswith(".py") else _gui_leaks)(REPO_ROOT / path))
        for path, expected in _KNOWN_LEAKS.items()
    }

    assert {path: gone for path, gone in stale.items() if gone} == {}


@pytest.mark.parametrize(
    ("source", "leaks"),
    [
        pytest.param('version = 2 if diagram_type == "datatype" else None', {"datatype"}, id="the-format-version"),
        pytest.param('kind = "swimlane"', {"swimlane"}, id="a-kind"),
        pytest.param('raise ValueError("message")', set(), id="an-ordinary-word"),
    ],
)
def test_the_detector_finds_what_the_survey_found(source: str, leaks: set[str], tmp_path: Path) -> None:
    module = tmp_path / "snippet.py"
    module.write_text(source, encoding="utf-8")

    assert _python_leaks(module) == leaks
