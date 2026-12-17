"""No drawing, preview or proposal made for a reader names what is outside their space. [4.6, I-20]

The walks of the writes (`test_no_write_of_a_space_reaches_another`, `test_no_tool_call_of_a_space_reaches_another`)
ask what an operation is addressed to and the members it is given. A diagram type also reads the model by a
road of its own, around what it is given: a lifeline is headed by the name of the element it is bound to, a
C4 view derives its neighbours, a preview lists what the view derives, the icon preview says what each
instance is drawn as, a binding proposal names the element it proposes. Each of those read the whole
repository, whoever the drawing was for. Here each is asked by Wanda, who writes the space `front`, naming
what the other space holds and, the same request, naming what does not exist: the two are answered alike,
neither says a hidden name or an id she did not send, and the other space is byte for byte what it was.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from src.domain.artifact_id import connection_id, stable_conn_id
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.mcp.artifact_mcp.write.diagram import artifact_create_diagram
from tests.support.drawn_for_a_space import (
    NO_ENTITY,
    NO_SYSTEM,
    OPEN_SYSTEM,
    SHUT_SYSTEM,
    Served,
    apart_from,
    c4_view_of,
    sequence_of,
    served_writer_of_front,
    told,
)
from tests.support.scoped_corpus import INSIDE, OPEN_A, OPEN_VIEW, SHUT_A, SHUT_INSIDE

_WRITE = mcp_artifact_server.mcp_write
_NO_RELATION = stable_conn_id(connection_id(NO_ENTITY, OPEN_A, "archimate-association"))


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> Served:
    return served_writer_of_front(tmp_path_factory.mktemp("drawn"))


@pytest.fixture(scope="module")
def her_sequence(served: Served) -> str:
    """A sequence diagram of her own, made by the system, which she may replace and edit."""
    stated = {k: v for k, v in sequence_of(OPEN_SYSTEM).items() if k not in ("entity_ids", "connection_ids")}
    made = artifact_create_diagram(**{**stated, "name": "Widget conversation"}, group="open",
                                   repo_root=str(served.root), dry_run=False)
    assert made["wrote"], made
    return str(made["artifact_id"])


def _content(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*")) if path.is_file() and ".arch-repo" not in path.parts
    }


def _rest(method: str, address: str | Callable[[str], str], body: Callable[[str], dict[str, Any]]) -> Any:
    def ask(served: Served, it: str, extra: str) -> str:
        where = address(extra) if callable(address) else address
        answer = served.asked(method, where, body(it))
        assert answer.status_code < 500, answer.text[:400]
        return f"{answer.status_code} {answer.text}"
    return ask


def _tool(mount: Any, tool: str, arguments: Callable[[str, str], dict[str, Any]]) -> Any:
    return lambda served, it, extra: served.called(mount, tool, arguments(it, extra))


def _seq(dry_run: bool, **more: Any) -> Callable[[str], dict[str, Any]]:
    return lambda it: {**sequence_of(it), **more, "dry_run": dry_run}


#: surface → how it is asked, given what it names and the sequence diagram of hers it may address.
_LIFELINE_SURFACES: dict[str, Any] = {
    "preview": _rest("post", "/api/diagrams/preview", lambda it: sequence_of(it)),
    **{
        f"{how} {'previewed' if dry_run else 'made'}": surface
        for dry_run in (True, False)
        for how, surface in (
            ("create", _rest("post", "/api/diagrams", _seq(dry_run, group="open"))),
            ("replace", _rest("put", lambda hers: f"/api/diagrams/{hers}", _seq(dry_run))),
            ("tool create", _tool(_WRITE, "artifact_create_diagram", lambda it, _hers, d=dry_run: {
                **{k: v for k, v in sequence_of(it).items() if k != "connection_ids"}, "group": "open",
                "dry_run": d})),
            ("tool edit", _tool(_WRITE, "artifact_edit_diagram", lambda it, hers, d=dry_run: {
                "artifact_id": hers, "diagram_entities": sequence_of(it)["diagram_entities"], "dry_run": d})),
        )
    },
}


@pytest.mark.parametrize("surface", sorted(_LIFELINE_SURFACES))
@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_a_lifeline_bound_to_what_she_cannot_read_is_drawn_as_one_bound_to_nothing(
    served: Served, her_sequence: str, surface: str,
) -> None:
    served.serve()
    before = _content(served.root)
    ask = _LIFELINE_SURFACES[surface]

    of_nothing = ask(served, NO_ENTITY, her_sequence)
    of_the_hidden = ask(served, SHUT_A, her_sequence)

    assert told(of_the_hidden, SHUT_A) == [], of_the_hidden[:600]
    assert apart_from(of_the_hidden, SHUT_A) == apart_from(of_nothing, NO_ENTITY)
    assert "already exists" not in of_nothing, "asked of a diagram the write would make"
    after = _content(served.root)
    assert {p: d for p, d in after.items() if "/closed/" in p} == {p: d for p, d in before.items() if "/closed/" in p}
    changed = [path for path in after if after[path] != before.get(path)]
    assert not [path for path in changed if any(
        hidden in (served.root / path).read_bytes() for hidden in (b"Widget Gamma", SHUT_A.encode()))]


@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_a_preview_derives_no_neighbour_she_cannot_read(served: Served) -> None:
    served.serve()

    previewed = served.asked("post", "/api/diagrams/preview", c4_view_of(OPEN_SYSTEM))

    assert previewed.status_code == 200, previewed.text[:400]
    assert [row["id"] for row in previewed.json()["derived_entities"]] == [OPEN_SYSTEM]
    assert told(previewed.text) == []


@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_the_context_of_a_view_she_reads_derives_no_neighbour_she_cannot_read(served: Served) -> None:
    """A view of hers stays hers to read when the other space later serves its scope: the context of it is
    derived as she reads the model, not as the model is."""
    served.serve()
    made = served.asked("post", "/api/diagrams", {**c4_view_of(OPEN_SYSTEM), "group": "open", "dry_run": False})
    assert made.status_code in (200, 201), made.text[:400]

    context = served.asked("get", f"/api/diagrams/{made.json()['artifact_id']}/context")

    assert context.status_code == 200, context.text[:400]
    assert [row["id"] for row in context.json()["derived_entities"]] == [OPEN_SYSTEM]
    assert told(context.text) == []


def test_the_icon_preview_says_nothing_of_what_she_cannot_read(served: Served) -> None:
    served.serve()

    def shown(instance: str) -> str:
        answer = served.asked("post", "/api/icons/preview", {
            "diagram_type": "c4-container", "diagram_entities": {"_scope_entity_id": OPEN_SYSTEM},
            "instances": [{"instance_id": instance}],
        })
        assert answer.status_code == 200, answer.text[:400]
        return answer.text

    of_the_hidden, of_nothing = shown(SHUT_SYSTEM), shown(NO_SYSTEM)

    assert told(of_the_hidden, SHUT_SYSTEM) == []
    assert apart_from(of_the_hidden, SHUT_SYSTEM) == apart_from(of_nothing, NO_SYSTEM)


@pytest.mark.parametrize(("named", "hidden", "nothing"), [
    ("entity_ids", SHUT_A, NO_ENTITY), ("connection_ids", SHUT_INSIDE, _NO_RELATION),
], ids=["element", "relation"])
def test_a_binding_proposal_names_nothing_she_cannot_read(
    served: Served, named: str, hidden: str, nothing: str,
) -> None:
    served.serve()

    def proposed(it: str) -> str:
        return served.called(_WRITE, "artifact_edit_diagram", {
            "artifact_id": OPEN_VIEW, "mode": "propose-bindings", named: [it, OPEN_SYSTEM, INSIDE]})

    of_the_hidden, of_nothing = proposed(hidden), proposed(nothing)

    assert told(of_the_hidden, hidden) == [], of_the_hidden[:600]
    assert apart_from(of_the_hidden, hidden) == apart_from(of_nothing, nothing)
    assert "Widget Front System" in of_the_hidden or named == "connection_ids", "what she reads is still named"
