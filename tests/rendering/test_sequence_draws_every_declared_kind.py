"""Every kind, sort and operator the sequence ontology declares is drawn (owner: close the notation gaps in 0.13.0).

The declaration once held lost, found and return messages, six of UML's interaction operators, references, boxes,
dividers and delays back as `undrawn`, because the renderer had no line for them. Each is drawn now; these tests
state the PlantUML line each one becomes, and that the declaration holds nothing back any more — so a kind added to
the ontology without a renderer line fails here rather than reaching a canvas that cannot show it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.sequence import module as sequence
from src.diagram_types.sequence.renderer import SequencePumlRenderer
from src.infrastructure.rendering.sentinel_links import sentinel_of


def _render(entities: dict[str, Any], connections: list[dict[str, object]] | None = None) -> str:
    return SequencePumlRenderer({}).render_body(
        "Flow", [], [], "sequence", Path("/tmp"), diagram_entities=entities, diagram_connections=connections or [],
    )


_LIFELINES = [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}, {"id": "c", "label": "C"}]


def _ends(message: str, source: str | None, target: str | None) -> list[dict[str, object]]:
    return [
        *([{"id": f"{message}-f", "conn_type": "seq-from", "source": message, "target": source}] if source else []),
        *([{"id": f"{message}-t", "conn_type": "seq-to", "source": message, "target": target}] if target else []),
    ]


def test_a_lost_message_ends_in_a_filled_circle_at_the_edge() -> None:
    puml = _render({"lifeline": _LIFELINES, "message": [{"id": "m", "label": "gone", "arrow": "lost"}]},
                   _ends("m", "a", None))
    assert "a ->o]: gone" in puml


def test_a_found_message_starts_from_a_filled_circle_at_the_edge() -> None:
    puml = _render({"lifeline": _LIFELINES, "message": [{"id": "m", "label": "came", "arrow": "found",
                                                         "activate_target": True}]},
                   _ends("m", None, "b"))
    assert "[o-> b ++: came" in puml


def test_a_return_names_no_end_and_answers_the_open_activation() -> None:
    messages = [{"id": "m1", "label": "call", "activate_target": True}, {"id": "m2", "label": "done",
                                                                          "arrow": "return"}]
    puml = _render({"lifeline": _LIFELINES, "message": messages}, _ends("m1", "a", "b"))
    assert puml.index("a -> b ++: call") < puml.index("return done")


@pytest.mark.parametrize("operator", ["seq", "strict", "neg", "assert", "ignore", "consider"])
def test_an_operator_without_a_plantuml_keyword_is_a_group_named_by_it(operator: str) -> None:
    grouping = {"id": "g", "kind": operator, "operands": [{"guard": "x, y", "start_message_id": "m",
                                                          "end_message_id": "m"}]}
    puml = _render({"lifeline": _LIFELINES, "message": [{"id": "m", "label": "go"}], "grouping": [grouping]},
                   _ends("m", "a", "b"))
    assert f"group {operator} [x, y]" in puml
    assert puml.index(f"group {operator}") < puml.index("a -> b: go") < puml.index("end")


def test_a_reference_covers_its_lifelines_after_its_message() -> None:
    entities = {"lifeline": _LIFELINES, "message": [{"id": "m1", "label": "one"}, {"id": "m2", "label": "two"}],
                "interaction_use": [{"id": "r", "label": "Log in", "lifeline_ids": ["a", "b"],
                                     "after_message_id": "m1"}]}
    puml = _render(entities, [*_ends("m1", "a", "b"), *_ends("m2", "b", "a")])
    assert puml.index("a -> b: one") < puml.index("ref over a, b : Log in") < puml.index("b -> a: two")


def test_a_reference_to_a_stored_diagram_links_its_name_to_it() -> None:
    """SQ-ref1: the name is a link the viewer opens; read back by the one sentinel reader, it is the diagram."""
    entities = {"lifeline": _LIFELINES, "message": [{"id": "m1", "label": "one"}],
                "interaction_use": [{"id": "r", "label": "Log in", "lifeline_ids": ["a", "b"],
                                     "refers_to": "SEQ@1.x.log-in"}]}
    line = next(one for one in _render(entities, _ends("m1", "a", "b")).splitlines() if one.startswith("ref over"))
    assert line == "ref over a, b : [[arch://SEQ@1.x.log-in Log in]]"
    assert sentinel_of(line) == "SEQ@1.x.log-in"


def test_a_box_frames_the_neighbouring_lifelines_it_names() -> None:
    puml = _render({"lifeline": _LIFELINES,
                    "participant_box": [{"id": "x", "label": "Back end", "first_lifeline_id": "b",
                                         "last_lifeline_id": "c"}]})
    lines = puml.splitlines()
    start = lines.index('box "Back end"')
    assert lines[start + 1:start + 4] == ['participant "B" as b', 'participant "C" as c', "end box"]
    assert lines.index('participant "A" as a') < start


def test_a_box_whose_ends_are_reversed_is_left_out_whole() -> None:
    puml = _render({"lifeline": _LIFELINES,
                    "participant_box": [{"id": "x", "first_lifeline_id": "c", "last_lifeline_id": "a"}]})
    assert "box" not in puml.replace("@startuml", "")


def test_dividers_and_delays_are_drawn_after_their_message_in_a_fixed_order() -> None:
    entities = {"lifeline": _LIFELINES, "message": [{"id": "m1", "label": "one"}, {"id": "m2", "label": "two"}],
                "divider": [{"id": "d", "label": "Phase two", "after_message_id": "m1"}],
                "delay": [{"id": "w", "label": "5 minutes", "after_message_id": "m1"}],
                "note": [{"id": "n", "text": "n", "lifeline_ids": ["a"], "after_message_id": "m1"}]}
    puml = _render(entities, [*_ends("m1", "a", "b"), *_ends("m2", "b", "a")])
    order = ["a -> b: one", "note right of a: n", "...5 minutes...", "== Phase two ==", "b -> a: two"]
    assert [puml.index(line) for line in order] == sorted(puml.index(line) for line in order)


def test_an_unlabelled_divider_and_delay_still_draw() -> None:
    puml = _render({"lifeline": _LIFELINES, "divider": [{"id": "d"}], "delay": [{"id": "w"}]})
    assert "== ==" in puml
    assert "\n...\n" in puml


def test_the_declaration_holds_nothing_back_from_the_canvas() -> None:
    undrawn = [facet for facet in sequence.structure.facets if type(facet).__name__ == "Undrawn"]
    assert undrawn == []
