"""An activity picture shows what its structure states: an end in another lane, a note on a decision, a
retry whose body leaves to an end.

Three shapes were stored and drawn as something else. A decision arm to an end placed in another lane had
no arrow: PlantUML draws nothing for an arm that holds only a lane change and an end, and the closing `stop`
the renderer then added stood in that lane as a circle nothing reached. A note on a decision was set before
the `if`, where the notation attaches it to the step above. A retry returning to the step that claims the
work was refused as a loop with two feet as soon as a decision in its body left to an end, and the picture
drawn instead showed the flow falling through to the failure.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.activity._step_cycles import cycles_of
from src.diagram_types.activity._step_graph import graph_from_declarations, lane_of_step
from src.diagram_types.activity.renderer import ActivityPumlRenderer


def _edge(kind: str, source: str, target: str) -> dict[str, object]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target}


def _in_lanes(**lane_of: str) -> list[dict[str, object]]:
    return [_edge("step-in-lane", step, lane) for step, lane in lane_of.items()]


_LANES = [{"id": "worker", "label": "Worker"}, {"id": "queue", "label": "Queue"}]


def _drawn(entities: dict[str, Any], connections: list[dict[str, object]]) -> list[str]:
    puml = ActivityPumlRenderer({}).render_body(
        "Run", [], [], "activity", Path("/tmp"), diagram_entities=entities, diagram_connections=connections,
    )
    lines = [line for line in puml.splitlines() if line]
    return lines[lines.index("start") + 1:lines.index("@enduml")]


def _plain(lines: list[str]) -> list[str]:
    """The lines with each sentinel link reduced to its text: `[[arch://id Text]]` reads `Text`."""
    return [re.sub(r"\[\[arch://\S+ ([^\]]*)\]\]", r"\1", line) for line in lines]


# ── an end in another lane ────────────────────────────────────────────────────


def _claim(*, the_failure_in: str, the_other_arm_ends: bool = True) -> list[str]:
    entities = {
        "swimlane": _LANES,
        "action": [{"id": "claim", "label": "Claim job"}, {"id": "run", "label": "Run job"},
                   *([] if the_other_arm_ends else [{"id": "report", "label": "Report"}])],
        "decision": [{"id": "leased", "condition": "leased", "then_label": "yes", "else_label": "no"}],
        "end": [{"id": "failed", "label": "FAILED", "end_kind": "stop"},
                {"id": "done", "label": "DONE", "end_kind": "stop"}],
    }
    after_the_run = [_edge("step-flow", "run", "done")] if the_other_arm_ends else [
        _edge("step-flow", "leased", "report"), _edge("step-flow", "run", "report"),
        _edge("step-flow", "report", "done"), *_in_lanes(report="worker")]
    return _plain(_drawn(entities, [
        *_in_lanes(claim="worker", leased="worker", run="worker", done="worker", failed=the_failure_in),
        _edge("step-flow", "claim", "leased"), _edge("step-then", "leased", "run"),
        _edge("step-else", "leased", "failed"), *after_the_run,
    ]))


def test_an_arm_to_an_end_in_another_lane_is_drawn_past_the_decision_where_its_arrow_is_drawn() -> None:
    lines = _claim(the_failure_in="queue")

    assert lines[lines.index("else (no)"):] == ["else (no)", "endif", "|Queue|", "-> FAILED;", "stop"]


@pytest.mark.parametrize("lane", ["queue", "worker"])
def test_no_closing_stop_is_added_below_a_flow_whose_every_path_has_ended(lane: str) -> None:
    """Below an `endif` nothing leaves, the notation draws a `stop` as a circle no arrow reaches."""
    lines = _claim(the_failure_in=lane)

    assert lines.count("stop") == 2, "one for each end the diagram states, and none of the renderer's own"


def test_an_arm_to_an_end_in_the_decision_s_own_lane_is_drawn_in_the_arm_as_before() -> None:
    lines = _claim(the_failure_in="worker")

    assert lines[lines.index("else (no)"):] == ["else (no)", "-> no\\nFAILED;", "stop", "endif"]


def test_where_another_arm_runs_on_past_the_decision_the_end_stays_in_its_arm_and_keeps_its_arrow() -> None:
    """Past the `endif` the end would be drawn on the path the other arm takes. In the arm, the notation
    draws its arrow only where no lane changes before it, so it is drawn in the lane the arm is in."""
    lines = _claim(the_failure_in="queue", the_other_arm_ends=False)

    arm = lines[lines.index("else (no)"):lines.index("endif")]
    assert arm == ["else (no)", "-> no\\nFAILED;", "stop"]


# ── a note on a decision ──────────────────────────────────────────────────────


def _checked(*, requeue_in: str) -> list[str]:
    entities = {
        "swimlane": _LANES,
        "action": [{"id": "claim", "label": "Claim job"}, {"id": "run", "label": "Run job"},
                   {"id": "requeue", "label": "Requeue"}],
        "decision": [{"id": "leased", "condition": "leased", "then_label": "yes", "else_label": "no"}],
        "note": [{"id": "memo", "text": "The lease is checked first"}],
        "end": [{"id": "done", "end_kind": "stop"}],
    }
    return _plain(_drawn(entities, [
        *_in_lanes(claim="worker", leased="worker", run="worker", done="worker", requeue=requeue_in),
        _edge("step-note-of", "memo", "leased"),
        _edge("step-flow", "claim", "leased"), _edge("step-then", "leased", "run"),
        _edge("step-else", "leased", "requeue"), _edge("step-flow", "leased", "done"),
    ]))


def test_a_note_on_a_decision_whose_arms_stay_in_one_lane_is_set_at_its_diamond() -> None:
    lines = _checked(requeue_in="worker")

    at = lines.index("if (leased?) then (yes)")
    assert lines[at + 1] == "note right: The lease is checked first"
    assert lines[at - 1] == ":Claim job;", "and not below the step above, which the notation would attach it to"


def test_a_note_on_a_decision_whose_arms_change_lane_is_drawn_once_and_attached_to_no_other_step() -> None:
    """In an arm, the pinned PlantUML draws the note once in every lane the decision reaches. Before the
    `if`, a plain note is attached to the step above; a floating one is attached to none."""
    lines = _checked(requeue_in="queue")

    at = lines.index("if (leased?) then (yes)")
    assert lines[at - 1] == "floating note right: The lease is checked first"
    assert [line for line in lines if "The lease is checked first" in line] == [lines[at - 1]]


# ── a retry whose body leaves to an end ───────────────────────────────────────

_RETRY_ENTITIES: dict[str, Any] = {
    "action": [{"id": "claim", "label": "Claim job"}, {"id": "run", "label": "Run job"},
               {"id": "wait", "label": "Back off"}],
    "decision": [{"id": "ok", "condition": "succeeded", "then_label": "yes", "else_label": "no"},
                 {"id": "again", "condition": "attempts left", "then_label": "yes", "else_label": "no"}],
    "end": [{"id": "done", "label": "DONE", "end_kind": "stop"},
            {"id": "failed", "label": "FAILED", "end_kind": "stop"}],
}
_RETRY = [
    _edge("step-flow", "claim", "run"), _edge("step-flow", "run", "ok"), _edge("step-then", "ok", "done"),
    _edge("step-else", "ok", "again"), _edge("step-then", "again", "wait"), _edge("step-flow", "wait", "claim"),
    _edge("step-else", "again", "failed"),
]


def test_a_retry_whose_body_holds_a_decision_leaving_to_an_end_is_a_loop_a_repeat_draws() -> None:
    graph = graph_from_declarations(_RETRY_ENTITIES, _RETRY)

    drawable, refused = cycles_of(graph, lane_of_step(_RETRY), start="claim")

    assert not refused, [cycle.reason for cycle in refused]
    (loop,) = drawable
    assert (loop.header, loop.condition, loop.backward, loop.exit_target) == ("claim", "again", ("wait",), "failed")


def test_the_retry_is_drawn_going_round_with_the_end_inside_it_and_the_failure_past_it() -> None:
    assert _plain(_drawn(_RETRY_ENTITIES, _RETRY)) == [
        "repeat",
        ":Claim job;",
        ":Run job;",
        "if (succeeded?) then (yes)",
        "-> yes\\nDONE;",
        "stop",
        "else (no)",
        "endif",
        "backward:Back off;",
        "repeat while (attempts left?) is (yes) not (no)",
        "-> FAILED;",
        "stop",
    ]


def test_a_body_decision_whose_leaving_arm_runs_on_is_still_refused_with_both_named() -> None:
    """An arm that leaves the loop and does not end has to be drawn after it, and a repeat has one way out."""
    entities = {**_RETRY_ENTITIES, "action": [*_RETRY_ENTITIES["action"], {"id": "log", "label": "Log"}]}
    running_on = [edge for edge in _RETRY if edge["id"] != "step-then-ok-done"] + [_edge("step-then", "ok", "log")]
    graph = graph_from_declarations(entities, running_on)

    drawable, refused = cycles_of(graph, lane_of_step(running_on), start="claim")

    assert not drawable
    assert "again" in refused[0].reason and "ok" in refused[0].reason
