"""Every surface reporting the installed product version reads it from the same owner."""

import ast
from pathlib import Path

from tests.support.source_paths import REPO_ROOT, SRC, python_sources

_OWNER = SRC / "infrastructure/product_version.py"
_METADATA = "importlib.metadata"
_LOOKUPS = {"version", "metadata", "distribution"}


def _metadata_lookups(tree: ast.Module) -> set[str]:
    lookups = {f"{_METADATA}.{name}" for name in _LOOKUPS}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == _METADATA and alias.asname:
                    lookups.update(f"{alias.asname}.{name}" for name in _LOOKUPS)
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            for alias in node.names:
                local = alias.asname or alias.name
                if node.module == "importlib" and alias.name == "metadata":
                    lookups.update(f"{local}.{name}" for name in _LOOKUPS)
                if node.module == _METADATA and alias.name in _LOOKUPS:
                    lookups.add(local)
    return lookups


def _reads_product_metadata(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lookups = _metadata_lookups(tree)
    return any(
        isinstance(node, ast.Call)
        and ast.unparse(node.func) in lookups
        and any(
            isinstance(arg, ast.Constant) and arg.value == "architectonic"
            for arg in (*node.args, *(keyword.value for keyword in node.keywords))
        )
        for node in ast.walk(tree)
    )


def test_only_product_version_reads_the_running_package_metadata() -> None:
    readers = {path for path in python_sources(SRC) if _reads_product_metadata(path)}

    assert _OWNER in readers
    assert not (duplicates := readers - {_OWNER}), (
        "Use product_version() for the installed Architectonic version: "
        + ", ".join(sorted(str(path.relative_to(REPO_ROOT)) for path in duplicates))
    )
