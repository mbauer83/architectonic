"""An answer's `warnings` are built by the one owner of how a diagnostic is told.

A warning is text a write, a render or a plan said, and such text can quote where the deployment keeps a
file: "Rendered PNG: /srv/…/rendered/x.png" reached callers of a deletion and of a layout write before
`diagnostic_text` existed, and afterwards from every answer assembled past it — promotion plans, group
deletions, the entity and connection a diagram element becomes, the GSN and viewpoint renders, the diagram
preview. The walks ask of each answer whether it names a place on the server, but only of the operations
and fixtures they reach; this asks the code instead: wherever a surface puts `warnings` into an answer, the
value is a call of the owner.

The same text reaches a caller by three other ways, and each is asked too: a result's `error` relayed under
`error`; a list of warnings joined into the message of a refusal or a failed render; and a result handed over
whole as `asdict(result)`, whose `warnings` field came along unread. A message told by the owner is joined, and
a result with warnings is answered through `told_answer`.

`TOLD_ELSEWHERE` holds what is not such a call, with the reason. It only shrinks.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache

from tests.support.source_paths import REPO_ROOT, SRC

#: The layers an answer is assembled in.
_SURFACES = ("src/infrastructure/rest", "src/infrastructure/mcp", "src/infrastructure/write")

#: What builds a list of messages as a caller is told them (`_issue_serialization`), and what is built of it.
_OWNERS = frozenset({"diagnostic_texts", "also_said", "_told", "diagnostic_text", "said_if_any", "told_answer"})

#: What a write or a render said, by the names a result or a caller keeps it under.
_SAID = frozenset({"warnings", "error_messages"})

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


def _relayed_errors(function: ast.AST) -> Iterator[ast.expr]:
    """Each value `function` puts under `error` that is another object's `error`, relayed as it was said."""
    for node in ast.walk(function):
        if isinstance(node, ast.Dict):
            yield from (
                value for key, value in zip(node.keys, node.values, strict=True)
                if isinstance(key, ast.Constant) and key.value == "error"
                and isinstance(value, ast.Attribute) and value.attr == "error"
                and not (isinstance(value.value, ast.Name) and value.value.id == "self")
            )


def _names_what_was_said(node: ast.expr) -> bool:
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name in _SAID
        case ast.BoolOp(values=values):
            return any(_names_what_was_said(value) for value in values)
    return False


def _joined_as_said(function: ast.AST) -> Iterator[ast.expr]:
    """Each list of warnings `function` joins into one message without the owner telling it."""
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and _called(node) == "join" and node.args and _names_what_was_said(node.args[0]):
            yield node


@dataclass(frozen=True)
class _Types:
    """What the source says of types, read once: which dataclasses carry `warnings`, what each function returns,
    and what each field of a dataclass holds."""

    saying: frozenset[str]
    returns: dict[str, set[str]]
    fields: dict[str, set[str]]


def _named_in(annotation: ast.expr | None) -> set[str]:
    """The names an annotation mentions: `Said | None` mentions `Said`."""
    return {node.id for node in ast.walk(annotation) if isinstance(node, ast.Name)} if annotation is not None else set()


def _is_a_dataclass(node: ast.ClassDef) -> bool:
    return any("dataclass" in ast.unparse(decorator) for decorator in node.decorator_list)


def read_types(sources: list[str]) -> _Types:
    saying: set[str] = set()
    returns: dict[str, set[str]] = {}
    fields: dict[str, set[str]] = {}
    for source in sources:
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                returns.setdefault(node.name, set()).update(_named_in(node.returns))
            if isinstance(node, ast.ClassDef) and _is_a_dataclass(node):
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                        fields.setdefault(item.target.id, set()).update(_named_in(item.annotation))
                        if item.target.id == "warnings":
                            saying.add(node.name)
    return _Types(frozenset(saying), returns, fields)


def _handed_over_whole(function: ast.FunctionDef | ast.AsyncFunctionDef, types: _Types) -> Iterator[ast.expr]:
    """Each `asdict(x)` in `function` whose `x` is, as far as the source says, a dataclass carrying `warnings`."""
    known: dict[str, set[str]] = {
        argument.arg: _named_in(argument.annotation) for argument in [*function.args.args, *function.args.kwonlyargs]
    }
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and (called := _called(node.value)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    known.setdefault(target.id, set()).update(types.returns.get(called, set()))
    for node in ast.walk(function):
        if not (isinstance(node, ast.Call) and _called(node) == "asdict" and node.args):
            continue
        match node.args[0]:
            case ast.Name(id=name):
                held = known.get(name, set())
            case ast.Attribute(attr=attr):
                held = types.fields.get(attr, set())
            case _:
                held = set()
        if held & types.saying:
            yield node


def warnings_told_past_the_owner(source: str, name: str, types: _Types | None = None) -> list[str]:
    """`name::function` for each function of `source` that tells a caller what was said otherwise than by the
    owner: `warnings` stated, an `error` relayed, warnings joined into a message, or a result handed over whole."""
    functions = [
        node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    known = types or _Types(frozenset(), {}, {})
    return sorted({
        f"{name}::{function.name}" for function in functions
        if any(_called(value) not in _OWNERS for value in _stated_values(function))
        or any(True for _ in _relayed_errors(function))
        or any(True for _ in _joined_as_said(function))
        or any(True for _ in _handed_over_whole(function, known))
    })


@cache
def _found() -> list[str]:
    types = read_types([path.read_text(encoding="utf-8") for path in sorted(SRC.rglob("*.py"))])
    return [
        finding
        for surface in _SURFACES
        for path in sorted((REPO_ROOT / surface).rglob("*.py"))
        if "/contracts/" not in path.as_posix()
        for finding in warnings_told_past_the_owner(
            path.read_text(encoding="utf-8"), path.relative_to(REPO_ROOT).as_posix(), types,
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


def test_the_scan_sees_an_error_relayed_warnings_joined_and_a_result_handed_over_whole() -> None:
    types = read_types([
        "@dataclass\nclass Said:\n    warnings: tuple[str, ...]\n",
        "def run() -> Said: ...\n",
    ])
    relayed = 'def answer(mat):\n    return {"error": mat.error}\n'
    joined = 'def answer(warnings):\n    raise HTTPException(500, f"failed: {\'; \'.join(warnings)}")\n'
    joined_told = 'def answer(w, roots):\n    raise RuntimeError("; ".join(diagnostic_texts(w.warnings, roots)))\n'
    whole = 'def answer():\n    result = run()\n    return asdict(result)\n'
    annotated = 'def answer(result: Said):\n    return asdict(result)\n'
    told = 'def answer(roots):\n    result = run()\n    return told_answer(result, roots)\n'

    for source in (relayed, joined, whole, annotated):
        assert warnings_told_past_the_owner(source, "a.py", types) == ["a.py::answer"], source
    for source in (joined_told, told):
        assert warnings_told_past_the_owner(source, "a.py", types) == [], source


def test_every_surface_states_its_warnings_through_the_owner() -> None:
    unregistered = sorted(set(_found()) - set(TOLD_ELSEWHERE))
    assert unregistered == [], (
        "These answers relay `warnings` as they were said. Build the list with `diagnostic_texts` "
        f"(src/application/verification/_issue_serialization.py): {unregistered}"
    )


def test_the_register_only_shrinks() -> None:
    stale = sorted(set(TOLD_ELSEWHERE) - set(_found()))
    assert stale == [], f"registered, and told by the owner now — remove the entry: {stale}"
