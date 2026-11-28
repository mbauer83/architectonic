"""The REST layer's engagement state is in one module, and the between-test reset empties it. [4b.1]

`state.py` used to hold the served engagement in five module globals, which made the process serve
exactly one and let anything read it without saying which it meant. What is served is now a registry in
`routers/_served.py`, read for the engagement the current unit of work is bound to.

Two things are held here, from the source rather than from a hand-kept list:

* `state.py` declares no module-level state at all — a global added there is engagement state outside
  the registry, which a second engagement would share;
* `_served.py` declares exactly the registry and its lock (which engagement a unit of work is about is
  bound in `application.addressed_engagement`, per unit of work, and is not process state), so the reset in
  `tests/support/rest_state.py` — serve nothing — leaves nothing behind for the next test on the same
  xdist worker.
"""

from __future__ import annotations

import ast
from pathlib import Path

from src.infrastructure.rest.routers import _served
from tests.support.rest_state import reset_state_for_test
from tests.support.source_paths import REST_ROUTERS

_SERVED_STATE = {"_lock", "_engagements"}


def _module_private_globals(module: Path) -> set[str]:
    """Underscore-prefixed module-level assignments — how a module spells state of its own."""
    tree = ast.parse(module.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in tree.body:
        targets = [node.target] if isinstance(node, ast.AnnAssign) else getattr(node, "targets", [])
        for target in targets:
            if isinstance(target, ast.Name) and target.id.startswith("_"):
                found.add(target.id)
    return found


def test_the_scan_reads_the_modules_it_means_to() -> None:
    # Without this, a parse that stopped finding names would report that there is no state.
    assert _module_private_globals(REST_ROUTERS / "_served.py") >= {"_engagements"}
    assert "def init_state(" in (REST_ROUTERS / "state.py").read_text(encoding="utf-8")


def test_state_keeps_no_module_state_of_its_own() -> None:
    assert _module_private_globals(REST_ROUTERS / "state.py") == set()


def test_the_registry_module_holds_the_registry_and_nothing_else() -> None:
    assert _module_private_globals(REST_ROUTERS / "_served.py") == _SERVED_STATE


def test_the_reset_leaves_nothing_served(tmp_path: Path) -> None:
    _served.serve(_served.ServedEngagement("ENG-X", repo=None, root=tmp_path))  # type: ignore[arg-type]
    assert _served.current() is not None

    reset_state_for_test()

    assert _served.served() == () and _served.current() is None
