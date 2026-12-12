"""An answer's `warnings` are built by the one owner of how a diagnostic is told.

A warning is text a write, a render or a plan said, and such text can quote where the deployment keeps a
file: "Rendered PNG: /srv/…/rendered/x.png" reached callers of a deletion and of a layout write before
`diagnostic_text` existed, and afterwards from every answer assembled past it — promotion plans, group
deletions, the entity and connection a diagram element becomes, the GSN and viewpoint renders, the diagram
preview. The walks ask of each answer whether it names a place on the server, but only of the operations
and fixtures they reach; this asks the code instead: wherever a surface puts `warnings` into an answer, the
value is a call of the owner.

`TOLD_ELSEWHERE` holds what is not such a call, with the reason. It only shrinks.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from tests.support.source_paths import REPO_ROOT

#: The layers an answer is assembled in.
_SURFACES = ("src/infrastructure/rest", "src/infrastructure/mcp", "src/infrastructure/write")

#: What builds a list of messages as a caller is told them (`_issue_serialization`), and what is built of it.
_OWNERS = frozenset({"diagnostic_texts", "also_said", "_told"})

#: `path::function` -> why its `warnings` are not a call of the owner. Shrink-only.
TOLD_ELSEWHERE: dict[str, str] = {}


def _is_a_count(node: ast.Dict) -> bool:
    """A verification's `counts` carries how many warnings there were beside how many errors and how much
    advice, which are numbers."""
    return {"errors", "advice"} <= {key.value for key in node.keys if isinstance(key, ast.Constant)}


def _called(value: ast.expr) -> str | None:
    if not isinstance(value, ast.Call):
        return None
    function = value.func
    return function.attr if isinstance(function, ast.Attribute) else getattr(function, "id", None)


def _stated_values(function: ast.AST) -> Iterator[ast.expr]:
    """Each value `function` puts under `warnings`: an entry of a dict it writes, or an item it assigns."""
    for node in ast.walk(function):
        if isinstance(node, ast.Dict) and not _is_a_count(node):
            yield from (
                value for key, value in zip(node.keys, node.values, strict=True)
                if isinstance(key, ast.Constant) and key.value == "warnings"
            )
        if isinstance(node, ast.Assign):
            yield from (
                node.value for target in node.targets
                if isinstance(target, ast.Subscript)
                and isinstance(target.slice, ast.Constant) and target.slice.value == "warnings"
            )


def warnings_told_past_the_owner(source: str, name: str) -> list[str]:
    """`name::function` for each function of `source` that states `warnings` otherwise than by the owner."""
    functions = [
        node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    return sorted({
        f"{name}::{function.name}" for function in functions
        if any(_called(value) not in _OWNERS for value in _stated_values(function))
    })


def _found() -> list[str]:
    return [
        finding
        for surface in _SURFACES
        for path in sorted((REPO_ROOT / surface).rglob("*.py"))
        if "/contracts/" not in path.as_posix()
        for finding in warnings_told_past_the_owner(
            path.read_text(encoding="utf-8"), path.relative_to(REPO_ROOT).as_posix(),
        )
    ]


def test_the_scan_sees_a_relayed_list_and_accepts_the_owners_call() -> None:
    relayed = 'def answer(plan):\n    return {"ok": True, "warnings": plan.warnings}\n'
    assigned = 'def answer(out, said):\n    out["warnings"] = [*said]\n    return out\n'
    told = 'def answer(plan, roots):\n    return {"warnings": diagnostic_texts(plan.warnings, roots)}\n'
    counted = 'def answer(n):\n    return {"errors": 0, "warnings": n, "advice": 0}\n'

    assert warnings_told_past_the_owner(relayed, "a.py") == ["a.py::answer"]
    assert warnings_told_past_the_owner(assigned, "a.py") == ["a.py::answer"]
    assert warnings_told_past_the_owner(told, "a.py") == []
    assert warnings_told_past_the_owner(counted, "a.py") == []


def test_every_surface_states_its_warnings_through_the_owner() -> None:
    unregistered = sorted(set(_found()) - set(TOLD_ELSEWHERE))
    assert unregistered == [], (
        "These answers relay `warnings` as they were said. Build the list with `diagnostic_texts` "
        f"(src/application/verification/_issue_serialization.py): {unregistered}"
    )


def test_the_register_only_shrinks() -> None:
    stale = sorted(set(TOLD_ELSEWHERE) - set(_found()))
    assert stale == [], f"registered, and told by the owner now — remove the entry: {stale}"
