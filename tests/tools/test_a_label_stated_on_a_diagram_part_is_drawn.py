"""What a sequence fragment, a lifeline and an activity end state to be read is drawn.

Three statements were stored and not drawn. A fragment's `label` beside a guard: `opt` and `alt` dropped the
label, `loop` drew it and dropped the guard. A lifeline bound to a model element and given no label was headed
by its own id, since the name was looked up under a field the stored diagram does not carry. An end's `label`
had no line in the picture at all, so three ends for three reasons were three identical circles.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.diagram_types.sequence.renderer import SequencePumlRenderer
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.patched_diagrams import entity, made, repository, stored_text


def _edge(kind: str, source: str, target: str) -> dict[str, object]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target}


_ASK_AND_ANSWER = [_edge("seq-from", "m1", "web"), _edge("seq-to", "m1", "adm"),
                   _edge("seq-from", "m2", "adm"), _edge("seq-to", "m2", "web")]


def _sequence(grouping: dict[str, Any], *, lifelines: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "lifeline": lifelines or [{"id": "adm", "label": "Admission"}, {"id": "web", "label": "Web"}],
        "message": [{"id": "m1", "label": "ask"}, {"id": "m2", "label": "answer"}],
        "grouping": [{"id": "g1", "operands": [
            {"guard": guard, "start_message_id": message, "end_message_id": message}
            for guard, message in zip(grouping.pop("guards"), ("m1", "m2"), strict=False)
        ], **grouping}],
    }


def _opened(**grouping: Any) -> str:
    puml = SequencePumlRenderer({}).render_body(
        "Admit", [], [], "sequence", Path("/tmp"), diagram_entities=_sequence(grouping),
        diagram_connections=_ASK_AND_ANSWER,
    )
    return next(line for line in puml.splitlines() if line.split(" ")[0] in ("group", grouping["kind"]))


@pytest.mark.parametrize(("kind", "label", "guards", "line"), [
    ("opt", "Only on weekdays", ["queue is open"], "group opt Only on weekdays [queue is open]"),
    ("alt", "Admission", ["accepted", "refused"], "group alt Admission [accepted]"),
    ("loop", "Polling", ["until done"], "group loop Polling [until done]"),
    ("opt", "Only on weekdays", [""], "group opt Only on weekdays"),
    ("group", "Transaction", ["in one unit"], "group Transaction [in one unit]"),
])
def test_a_fragment_stating_a_label_draws_it_beside_its_operator_and_keeps_its_guard(
    kind: str, label: str, guards: list[str], line: str,
) -> None:
    assert _opened(kind=kind, label=label, guards=guards) == line


@pytest.mark.parametrize(("kind", "label", "guards", "line"), [
    ("opt", "", ["queue is open"], "opt queue is open"),
    ("loop", "until done", [""], "loop until done"),
    ("group", "Transaction", [""], "group Transaction"),
])
def test_a_fragment_stating_one_of_the_two_is_drawn_as_it_was(
    kind: str, label: str, guards: list[str], line: str,
) -> None:
    assert _opened(kind=kind, label=label, guards=guards) == line


def test_a_stored_lifeline_bound_to_an_element_is_headed_by_the_element_s_name(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    service = entity(repo, "application-component", "Admission Service")
    desk = entity(repo, "application-component", "Service Desk")
    stated = _sequence(
        {"kind": "opt", "guards": ["queue is open"]},
        lifelines=[{"id": "adm", "binding": {"target": {"entity_id": service}}}, {"id": "web"},
                   {"id": "ops", "label": "Operations", "binding": {"target": {"entity_id": desk}}}],
    )

    diagram = made(mcp.artifact_create_diagram(
        diagram_type="sequence", name="Admit", diagram_entities=stated, diagram_connections=_ASK_AND_ANSWER,
        dry_run=False, repo_root=str(repo),
    ))

    body = stored_text(repo, diagram)
    assert 'participant "Admission Service" as adm' in body
    assert 'participant "web" as web' in body, "an unbound lifeline with no label keeps its id"
    assert 'participant "Operations" as ops' in body, "a stated label is the author's"


def _activity(*, end: dict[str, Any], after_an_action: bool) -> list[str]:
    arm = [_edge("step-else", "d", "a"), _edge("step-flow", "a", "e")] if after_an_action else [
        _edge("step-else", "d", "e")]
    puml = ActivityPumlRenderer({}).render_body(
        "Run", [], [], "activity", Path("/tmp"),
        diagram_entities={
            "decision": [{"id": "d", "condition": "leased", "then_label": "yes", "else_label": "no"}],
            "action": [{"id": "a", "label": "Give up"}, {"id": "w", "label": "Work"}],
            "end": [{"id": "e", **end}, {"id": "done", "end_kind": "stop"}],
        },
        diagram_connections=[_edge("step-then", "d", "w"), _edge("step-flow", "w", "done"), *arm],
    )
    lines = puml.splitlines()
    return lines[lines.index("else (no)") + 1:lines.index("endif")]


@pytest.mark.parametrize(("end_kind", "keyword"), [("stop", "stop"), ("detach", "end")])
def test_an_end_s_label_is_set_on_the_arrow_into_it(end_kind: str, keyword: str) -> None:
    arm = _activity(end={"label": "FAILED: no lease", "end_kind": end_kind}, after_an_action=True)

    assert arm[-2:] == ["-> FAILED: no lease;", keyword]


def test_an_end_that_opens_an_arm_keeps_the_arm_s_label_over_its_own() -> None:
    """A label on an arm's first arrow replaces the arm's, so the two are set one over the other."""
    arm = _activity(end={"label": "FAILED: no lease", "end_kind": "stop"}, after_an_action=False)

    assert arm == ["-> no\\nFAILED: no lease;", "stop"]


def test_an_end_stating_no_label_and_a_kill_draw_no_arrow_text() -> None:
    """A kill draws no arrow, so there is nothing for its label to be set on."""
    assert _activity(end={"end_kind": "stop"}, after_an_action=True)[-1:] == ["stop"]
    killed = _activity(end={"label": "FAILED", "end_kind": "kill"}, after_an_action=True)
    assert not [line for line in killed if line.startswith("->")]
