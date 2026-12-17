"""An activity picture draws a decision's note, a note on the way back round a loop, and an arm's loop that
ends, as the structure states them.

A note on a decision whose arm is an end was set inside the `if`, where it raised the diamond so that the
end was drawn above it on a line that read as the flow going back. A note on the single step a loop draws
on its way back (`backward:`) was not emitted at all. A flow whose every path ended inside a decision's
arms got a closing `stop` no arrow reached as soon as one arm held a loop. Each verified clean, so only
the picture showed it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.diagram_types.activity._step_graph import graph_from_declarations
from src.diagram_types.activity.renderer import ActivityPumlRenderer


def _edge(kind: str, source: str, target: str) -> dict[str, object]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target}


def _decision(step_id: str, condition: str) -> dict[str, str]:
    return {"id": step_id, "condition": condition, "then_label": "yes", "else_label": "no"}


def _drawn(entities: dict[str, Any], connections: list[dict[str, object]]) -> list[str]:
    puml = ActivityPumlRenderer({}).render_body(
        "Run", [], [], "activity", Path("/tmp"), diagram_entities=entities, diagram_connections=connections,
    )
    lines = [line for line in puml.splitlines() if line]
    plain = [re.sub(r"\[\[arch://\S+ ([^\]]*)\]\]", r"\1", line) for line in lines]
    return plain[plain.index("start") + 1:plain.index("@enduml")]


# ── a note on a decision one of whose arms is an end ─────────────────────────


def _noted_decision(*, opens_a_loop: bool, then_ends: bool = True) -> list[str]:
    actions = [{"id": "check", "label": "Check"}, {"id": "run", "label": "Run the step"},
               {"id": "write", "label": "Write"},
               *([] if then_ends else [{"id": "proceed", "label": "Proceed"}])]
    decisions = [_decision("due", "Deadline passed?")]
    edges = [
        _edge("step-flow", "check", "due"),
        _edge("step-then", "due", "early" if then_ends else "proceed"),
        _edge("step-else", "due", "run"),
        _edge("step-note-of", "note", "due"),
    ]
    if not then_ends:
        edges.append(_edge("step-flow", "proceed", "early"))
    if opens_a_loop:
        actions.append({"id": "next", "label": "Next step"})
        decisions.append(_decision("more", "More?"))
        edges += [_edge("step-flow", "run", "more"), _edge("step-then", "more", "next"),
                  _edge("step-flow", "next", "due"), _edge("step-else", "more", "write")]
    else:
        edges.append(_edge("step-flow", "run", "write"))
    edges.append(_edge("step-flow", "write", "done"))
    entities = {
        "action": actions, "decision": decisions,
        "end": [{"id": "early", "end_kind": "stop"}, {"id": "done", "end_kind": "stop"}],
        "note": [{"id": "note", "side": "left", "text": "A note on the decision."}],
    }
    return _drawn(entities, edges)


def test_a_note_on_a_decision_whose_arm_ends_floats_before_the_if() -> None:
    lines = _noted_decision(opens_a_loop=False)
    note = lines.index("floating note left: A note on the decision.")
    assert lines[note + 1].startswith("if (Deadline passed?)"), lines
    assert sum("note" in line for line in lines) == 1, lines


def test_directly_after_repeat_it_floats_before_the_repeat() -> None:
    """A floating note right after `repeat` is drawn in the flow, which then runs into it and stops."""
    lines = _noted_decision(opens_a_loop=True)
    note = lines.index("floating note left: A note on the decision.")
    assert lines[note + 1] == "repeat", lines
    assert lines[note + 2].startswith("if (Deadline passed?)"), lines


def test_a_note_on_a_decision_whose_arms_go_on_stays_in_its_first_arm() -> None:
    lines = _noted_decision(opens_a_loop=False, then_ends=False)
    opened = next(i for i, line in enumerate(lines) if line.startswith("if (Deadline passed?)"))
    assert lines[opened + 1] == "note left: A note on the decision.", lines
    assert not any(line.startswith("floating") for line in lines), lines


# ── a note on the step on the way back ────────────────────────────────────────


def test_a_note_on_the_step_on_the_way_back_is_drawn_on_it() -> None:
    entities = {
        "action": [{"id": "check", "label": "Check"}, {"id": "work", "label": "Work"},
                   {"id": "wait", "label": "Wait a while"}, {"id": "quit", "label": "Give up"}],
        "decision": [_decision("again", "Again?")],
        "note": [{"id": "note", "side": "right", "text": "Backs off before the next attempt."}],
    }
    edges = [
        _edge("step-flow", "check", "work"), _edge("step-flow", "work", "again"),
        _edge("step-then", "again", "wait"), _edge("step-flow", "wait", "work"),
        _edge("step-else", "again", "quit"), _edge("step-note-of", "note", "wait"),
    ]
    lines = _drawn(entities, edges)
    back = lines.index("backward:Wait a while;")
    assert lines[back + 1] == "note right: Backs off before the next attempt.", lines


# ── a loop inside an arm, every path ending ───────────────────────────────────


def _every_path_ends_with_a_loop_in_an_arm() -> tuple[dict[str, Any], list[dict[str, object]]]:
    entities = {
        "swimlane": [{"id": "w", "label": "W"}, {"id": "x", "label": "X"}],
        "action": [{"id": "check", "label": "Check"}, {"id": "work", "label": "Work"},
                   {"id": "quit", "label": "Give up"}, {"id": "refuse", "label": "Refuse"}],
        "decision": [_decision("admitted", "Admitted?"), _decision("again", "Again?")],
        "end": [{"id": "e1", "end_kind": "stop"}, {"id": "e2", "end_kind": "stop"}],
    }
    edges = [
        _edge("step-flow", "check", "admitted"),
        _edge("step-then", "admitted", "work"), _edge("step-flow", "work", "again"),
        _edge("step-then", "again", "work"), _edge("step-else", "again", "quit"),
        _edge("step-flow", "quit", "e2"),
        _edge("step-else", "admitted", "refuse"), _edge("step-flow", "refuse", "e1"),
        *(_edge("step-in-lane", step, "w") for step in ("check", "admitted", "refuse", "e1")),
        *(_edge("step-in-lane", step, "x") for step in ("work", "again", "quit", "e2")),
    ]
    return entities, edges


def test_no_stop_follows_a_flow_whose_every_path_ended_in_an_arm_holding_a_loop() -> None:
    lines = _drawn(*_every_path_ends_with_a_loop_in_an_arm())
    assert lines[-1] == "endif", lines
    assert lines.count("stop") == 2, lines


def test_coming_round_a_loop_is_not_running_out() -> None:
    graph = graph_from_declarations(*_every_path_ends_with_a_loop_in_an_arm())
    assert graph.nothing_runs_out("check")
    assert not graph.ends_on_every_path("check"), "the stricter question still counts the way round"
