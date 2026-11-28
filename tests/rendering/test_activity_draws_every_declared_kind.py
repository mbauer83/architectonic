"""Every kind and connection the activity ontology declares is drawn (owner Q5: close the notation gaps in 0.13.0).

The declaration once held switches, ends, object nodes, interruptible regions, else-if arms, cases, object flows
and region edges back as `undrawn`, because the renderer had no line for them. Each is drawn now; these tests state
the PlantUML line each one becomes — and that the declaration holds nothing back any more — and the last one renders
a diagram holding every kind through the bundled PlantUML, so a line the pinned version refuses fails here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.activity import module as activity
from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.domain.diagrams.structure.facets import Undrawn
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available


def _render(entities: dict[str, Any], connections: list[dict[str, object]]) -> str:
    return ActivityPumlRenderer({}).render_body(
        "Flow", [], [], "activity", Path("/tmp"), diagram_entities=entities, diagram_connections=connections,
    )


def _edge(kind: str, source: str, target: str, **fields: str) -> dict[str, object]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target, **fields}


def _actions(*ids: str) -> list[dict[str, str]]:
    return [{"id": one, "label": one.upper()} for one in ids]


def _lines(puml: str) -> list[str]:
    return puml[puml.index("start\n"):].splitlines()


def test_the_declaration_holds_nothing_back() -> None:
    assert tuple(activity.structure.of_type(Undrawn)) == ()


def test_an_else_if_arm_sits_between_then_and_else_without_a_second_sentinel() -> None:
    """The decision's own `if` draws it; a sentinel on the else-if would count it twice (W050)."""
    puml = _render(
        {"decision": [{"id": "d", "condition": "fresh", "then_label": "yes", "else_label": "no"}],
         "action": _actions("a", "b", "c", "z")},
        [_edge("step-then", "d", "a"), _edge("step-elseif", "d", "b", condition="stale", label="old"),
         _edge("step-else", "d", "c"), *(_edge("step-flow", one, "z") for one in "abc")],
    )
    assert ("if ([[arch://d fresh?]]) then (yes)\n:[[arch://a A]];\nelseif (stale?) then (old)\n:[[arch://b B]];\n"
            "else (no)\n:[[arch://c C]];\nendif\n:[[arch://z Z]];") in puml


def test_a_switch_draws_a_case_per_arm_and_meets_after_it() -> None:
    puml = _render(
        {"switch": [{"id": "s", "expression": "channel"}], "action": _actions("a", "b", "z")},
        [_edge("step-case", "s", "a", label="mail"), _edge("step-case", "s", "b", label="post"),
         _edge("step-flow", "a", "z"), _edge("step-flow", "b", "z")],
    )
    assert ("switch ([[arch://s channel?]])\ncase (mail)\n:[[arch://a A]];\ncase (post)\n:[[arch://b B]];\n"
            "endswitch\n:[[arch://z Z]];") in puml


def test_a_switch_whose_case_changes_lane_asks_down_an_if_chain() -> None:
    """The pinned PlantUML draws a lane-changing case twice; the same question asked down `if`/`elseif` does not."""
    puml = _render(
        {"swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "Sys"}],
         "switch": [{"id": "s", "expression": "channel"}], "action": _actions("a", "b", "c")},
        [_edge("step-case", "s", "a", label="mail"), _edge("step-case", "s", "b", label="post"),
         _edge("step-case", "s", "c", label="fax"),
         *(_edge("step-in-lane", one, "sys") for one in ("s", "a", "c")), _edge("step-in-lane", "b", "you")],
    )
    assert "switch" not in puml
    assert "if ([[arch://s channel?]]) then (mail)" in puml
    assert "elseif (channel?) then (post)" in puml and "else (fax)" in puml


@pytest.mark.parametrize(("end_kind", "line"), [("stop", "stop"), ("kill", "kill"), ("detach", "end")])
def test_an_end_after_a_step_is_its_keyword(end_kind: str, line: str) -> None:
    """A detach ends only its own path: UML's flow final, which PlantUML draws for `end`."""
    puml = _render({"action": _actions("a", "b"), "decision": [{"id": "d", "condition": "c"}],
                    "end": [{"id": "e", "end_kind": end_kind}]},
                   [_edge("step-then", "d", "a"), _edge("step-flow", "a", "e"), _edge("step-else", "d", "b")])
    assert f":[[arch://a A]];\n{line}\nelse" in puml


def test_a_kill_first_in_its_arm_is_the_circled_cross_plantuml_accepts_there() -> None:
    puml = _render({"action": _actions("b"), "decision": [{"id": "d", "condition": "c"}],
                    "end": [{"id": "e", "end_kind": "kill"}]},
                   [_edge("step-then", "d", "e"), _edge("step-else", "d", "b")])
    assert "then ()\nend\nelse" in puml


def test_an_arm_that_ends_on_its_own_does_not_stop_the_others_meeting() -> None:
    puml = _render(
        {"decision": [{"id": "d", "condition": "c"}], "action": _actions("a", "b", "z"),
         "end": [{"id": "e", "end_kind": "stop"}]},
        [_edge("step-then", "d", "a"), _edge("step-elseif", "d", "e", condition="late", label="late"),
         _edge("step-else", "d", "b"), _edge("step-flow", "a", "z"), _edge("step-flow", "b", "z")],
    )
    assert _lines(puml).count(":[[arch://z Z]];") == 1
    assert "endif\n:[[arch://z Z]];" in puml


def test_the_body_ends_on_its_own_end_without_a_second_stop() -> None:
    puml = _render({"action": _actions("a"), "end": [{"id": "e", "end_kind": "kill"}]},
                   [_edge("step-flow", "a", "e")])
    assert puml.rstrip().endswith(":[[arch://a A]];\nkill\n\n@enduml")


def test_an_object_node_is_a_box_on_the_flow_with_its_state_under_its_name() -> None:
    puml = _render({"action": _actions("a", "b"), "object_node": [{"id": "o", "label": "Order", "state": "paid"}]},
                   [_edge("object-flow", "a", "o"), _edge("object-flow", "o", "b")])
    assert ":[[arch://a A]];\n:[[arch://o Order]]\\n[paid]; <<object>>\n:[[arch://b B]];" in puml


def test_a_region_boxes_its_steps_and_says_where_an_interruption_goes() -> None:
    puml = _render(
        {"action": _actions("a", "b", "c", "r"), "interruptible_region": [{"id": "x", "label": "Cancel"}]},
        [_edge("step-flow", "a", "b"), _edge("step-flow", "b", "c"), _edge("region-contains", "x", "b"),
         _edge("region-interrupt", "x", "r")],
    )
    assert (':[[arch://a A]];\ngroup "[[arch://x Cancel — interrupted: on to R]]" {\n:[[arch://b B]];\n}\n'
            ':[[arch://c C]];') in puml


def test_a_region_inside_a_partition_nests_and_both_close_where_their_steps_end() -> None:
    puml = _render(
        {"action": _actions("a", "b", "c"), "partition": [{"id": "p", "label": "P"}],
         "interruptible_region": [{"id": "x", "label": "X"}]},
        [_edge("step-flow", "a", "b"), _edge("step-flow", "b", "c"), _edge("step-contains", "p", "a"),
         _edge("step-contains", "p", "b"), _edge("region-contains", "x", "b")],
    )
    assert ('partition "[[arch://p P]]" {\n:[[arch://a A]];\ngroup "[[arch://x X]]" {\n:[[arch://b B]];\n}\n}\n'
            ':[[arch://c C]];') in puml


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_diagram_holding_every_kind_renders_clean(tmp_path: Path) -> None:
    entities: dict[str, Any] = {
        "swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
        "action": _actions("a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9"),
        "decision": [{"id": "d1", "condition": "valid", "then_label": "yes", "else_label": "no"}],
        "switch": [{"id": "s1", "expression": "channel"}], "fork": [{"id": "f1"}],
        "end": [{"id": "e1", "end_kind": "kill"}], "object_node": [{"id": "o1", "label": "Order", "state": "paid"}],
        "partition": [{"id": "p1", "label": "Group"}], "interruptible_region": [{"id": "r1", "label": "Cancel"}],
        "note": [{"id": "n1", "text": "a note"}],
    }
    connections = [
        *(_edge("step-in-lane", one, "you") for one in ("a1", "a3", "o1", "a6", "e1")),
        *(_edge("step-in-lane", one, "sys") for one in ("a2", "d1", "a4", "s1", "a5", "a7", "f1", "a8", "a9")),
        _edge("object-flow", "a1", "o1"), _edge("object-flow", "o1", "a2"), _edge("step-flow", "a2", "d1"),
        _edge("step-then", "d1", "a4"), _edge("step-elseif", "d1", "e1", condition="late", label="late"),
        _edge("step-else", "d1", "a3"), _edge("step-flow", "a4", "s1"), _edge("step-flow", "a3", "s1"),
        _edge("step-case", "s1", "a5", label="mail"), _edge("step-case", "s1", "a6", label="post"),
        _edge("step-flow", "a5", "f1"), _edge("step-flow", "a6", "f1"),
        _edge("step-fork-branch", "f1", "a7"), _edge("step-fork-branch", "f1", "a8"),
        _edge("step-contains", "p1", "a2"), _edge("step-contains", "p1", "d1"),
        _edge("region-contains", "r1", "a7"), _edge("region-interrupt", "r1", "a9"),
        _edge("step-note-of", "n1", "a2"),
    ]
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)

    svg, warnings = render_puml_svg(_render(entities, connections), tmp_path, "activity")

    assert svg is not None and warnings == [], warnings


def test_an_unlabelled_decision_draws_empty_arm_labels_and_invents_no_yes_or_no() -> None:
    """AC-11 (owner, 2026-11-28): an arm the author has not labelled yet is drawn bare, never as "yes"/"no"."""
    puml = _render(
        {"decision": [{"id": "d", "condition": "fresh", "then_label": "", "else_label": ""}],
         "action": _actions("a", "b", "c", "z")},
        [_edge("step-then", "d", "a"), _edge("step-elseif", "d", "b", condition="stale"),
         _edge("step-else", "d", "c"), *(_edge("step-flow", one, "z") for one in ("a", "b", "c"))],
    )

    assert "then ()" in puml and "else ()" in puml
    assert "(yes)" not in puml and "(no)" not in puml


def test_an_unlabelled_returning_arm_says_only_where_it_returns() -> None:
    """A back edge with no label of its own reads "back to …", not ", back to …"."""
    puml = _render(
        {"decision": [{"id": "d", "condition": "again", "then_label": "", "else_label": ""}],
         "action": _actions("a", "y", "z")},
        [_edge("step-flow", "a", "y"), _edge("step-flow", "y", "d"), _edge("step-then", "d", "z"),
         _edge("step-else", "d", "y"), _edge("step-flow", "z", "y")],
    )

    assert "(, back to" not in puml and "(yes" not in puml and "(no" not in puml
