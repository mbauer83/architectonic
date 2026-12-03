"""Every place that starts git gives it the allow-listed environment (acceptance 1.9a; C12, SC20).

A git process inherits its environment, and so does whatever a repository's configuration makes git start.
The allow-list is decided once (`src.application.git_process_environment`); this holds every call that
starts git to it, by reading the source: a call whose program is `git` must pass `env=`, and the module it
is in must take that environment from the one owner.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.support.source_paths import REPO_ROOT, SRC, python_sources

_OWNER = SRC / "application" / "git_process_environment.py"
_SPAWNING = frozenset({"run", "Popen", "check_output", "check_call", "call", "create_subprocess_exec"})
_ALLOW_LIST = "git_process_environment"


def _program(call: ast.Call) -> str | None:
    """The program a subprocess call starts, where the source states it as a literal."""
    if not call.args:
        return None
    first = call.args[0]
    if isinstance(first, ast.List | ast.Tuple) and first.elts:
        first = first.elts[0]
    return first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None


def _starts_git(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _SPAWNING
        and _program(node) == "git"
    )


def _git_spawns(path: Path) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node for node in ast.walk(tree) if _starts_git(node)]  # type: ignore[misc]


def _passes_the_allow_list(call: ast.Call) -> bool:
    """Whether `env=` is the owner's result, or a mapping built by spreading it and adding to it."""
    env = next((keyword.value for keyword in call.keywords if keyword.arg == "env"), None)
    if env is None:
        return False
    names = {node.func.id for node in ast.walk(env) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    return _ALLOW_LIST in names


@pytest.mark.verifies("REQ@1796315253.1C92wEY")
def test_every_call_that_starts_git_passes_the_allow_listed_environment() -> None:
    spawning = {path: _git_spawns(path) for path in python_sources(SRC)}
    found = {path: calls for path, calls in spawning.items() if calls}

    unlisted = [
        f"{path.relative_to(REPO_ROOT)}:{call.lineno}"
        for path, calls in found.items() for call in calls
        if not _passes_the_allow_list(call)
    ]

    assert len(found) >= 8, "the scan finds the places git is started"
    assert unlisted == [], (
        "these calls start git without `env=git_process_environment(...)`, so the process — and any hook, "
        f"helper or monitor a repository's configuration names — inherits the backend's environment: {unlisted}"
    )


def test_the_detector_sees_a_spawn_without_the_allow_list() -> None:
    bare = ast.parse('subprocess.run(["git", "status"], cwd=repo)').body[0].value  # type: ignore[attr-defined]
    inherited = ast.parse('subprocess.run(["git", "status"], env=os.environ.copy())').body[0].value  # type: ignore[attr-defined]
    listed = ast.parse('subprocess.run(["git", "x"], env={**git_process_environment(), "A": "b"})').body[0].value  # type: ignore[attr-defined]
    exec_form = ast.parse('asyncio.create_subprocess_exec("git", *args, env=git_environment())').body[0].value  # type: ignore[attr-defined]

    assert _starts_git(bare) and not _passes_the_allow_list(bare)
    assert _starts_git(inherited) and not _passes_the_allow_list(inherited)
    assert _starts_git(listed) and _passes_the_allow_list(listed)
    assert _starts_git(exec_form) and not _passes_the_allow_list(exec_form)


def test_the_owner_exists() -> None:
    assert _OWNER.is_file()
