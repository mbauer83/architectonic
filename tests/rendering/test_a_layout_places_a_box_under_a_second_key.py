"""`Layout.with_boxes_also_under` and `BoxSwitching.handed_over`: a box handed over is placed under its new key.

A computed box is placed under its rule key; written down as a grouping, it is the same box under the grouping's
id. The switching says which id each rule key became once its groupings are identified, and the layout places
and stacks the grouping as the rule did, keeping the rule's own entry and any placement the id already has.
"""

from __future__ import annotations

from src.domain.artifact_id import stable_id
from src.domain.diagrams.authored_groupings import with_grouping_ids
from src.domain.diagrams.layout.layout_block import Layout, Placed
from src.infrastructure.rendering.layout.box_switching import BoxSwitching

RULE, OTHER = "rule:domain=business", "rule:domain=application"


def test_a_box_placed_under_a_rule_is_placed_and_stacked_under_the_grouping_as_well() -> None:
    layout = Layout(boxes={RULE: Placed(10, 20, 300, 120)}, z={RULE: 2})

    carried = layout.with_boxes_also_under({RULE: "g-1"})

    assert carried.boxes == {RULE: Placed(10, 20, 300, 120), "g-1": Placed(10, 20, 300, 120)}
    assert carried.z == {RULE: 2, "g-1": 2}


def test_a_placement_the_grouping_already_has_is_kept() -> None:
    layout = Layout(boxes={RULE: Placed(10, 20, 300, 120), "g-1": Placed(0, 0, 50, 50)})

    assert layout.with_boxes_also_under({RULE: "g-1"}).boxes["g-1"] == Placed(0, 0, 50, 50)


def test_a_rule_the_layout_does_not_place_places_nothing() -> None:
    layout = Layout(boxes={RULE: Placed(10, 20, 300, 120)})

    assert layout.with_boxes_also_under({OTHER: "g-2"}) == layout


def test_the_switching_names_the_id_each_box_written_down_became_once_identified() -> None:
    business, application = {"label": "Business", "rule": {"domain": "business"}}, {"label": "Application"}
    switching = BoxSwitching([business, application], written_by_rule_key={RULE: business})

    assert switching.handed_over == {}, "no id is known before the groupings are identified"
    identified = switching.identified("DIA@1.abc")

    expected = with_grouping_ids([business, application], diagram_id=stable_id("DIA@1.abc"))
    assert identified.groupings == expected
    assert identified.handed_over == {RULE: expected[0]["id"]}
    assert identified.written_by_rule_key[RULE] is identified.groupings[0]
