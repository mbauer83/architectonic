"""Only the standalone scope owner may interpret the conventional enterprise directory name."""

import ast
from pathlib import Path

from tests.support.source_paths import REPO_ROOT, SRC, python_sources

_OWNER = Path("src/domain/repository/repo_scope.py")
# Review creates a worktree with the conventional name for legacy path-only consumers.
_REHEARSAL = Path("src/infrastructure/enterprise_review/accept_tree.py")


def _enterprise_directory_uses(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == "enterprise-repository"
    ]


def test_the_enterprise_directory_convention_has_one_reader() -> None:
    assert _enterprise_directory_uses(REPO_ROOT / _OWNER)
    offenders = {
        str(relative): lines
        for path in python_sources(SRC)
        if (relative := path.relative_to(REPO_ROOT)) not in {_OWNER, _REHEARSAL}
        and (lines := _enterprise_directory_uses(path))
    }
    assert not offenders, f"Use the configured repository tier or the standalone scope owner: {offenders}"


def test_the_detector_finds_a_new_directory_name_reader(tmp_path: Path) -> None:
    source = tmp_path / "duplicate.py"
    source.write_text('tier = "enterprise" if path.name == "enterprise-repository" else "engagement"')
    assert _enterprise_directory_uses(source) == [1]
