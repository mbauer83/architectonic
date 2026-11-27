"""A kind whose fields must name a node of another kind cannot be created before one is there.

A note names the lifelines it sits against (a reference with a minimum of one); a fragment spans messages and a
box frames lifelines (spans). Each has the same need a placement has, stated in a field rather than a connection,
so the palette and the add menu treat it the same: an empty sequence diagram offers a lifeline, not a note.
"""

from __future__ import annotations

from src.diagram_types.sequence import module as sequence
from src.domain.diagrams.structure.content import diagram_content
from src.domain.diagrams.structure.offers import Disabled, Enabled, palette_offer, placement_offers
from src.domain.diagrams.structure.prerequisites import prerequisites


def test_a_required_reference_and_a_span_each_name_their_kind_as_a_prerequisite() -> None:
    declaration = sequence.structure

    assert [need.kind for need in prerequisites(declaration, "note")] == ["lifeline"]
    assert [need.kind for need in prerequisites(declaration, "grouping")] == ["message"]
    assert [need.kind for need in prerequisites(declaration, "participant_box")] == ["lifeline"]


def test_an_optional_reference_is_no_prerequisite() -> None:
    assert prerequisites(sequence.structure, "divider") == ()


def test_an_empty_sequence_diagram_offers_no_note_until_a_lifeline_is_there() -> None:
    empty = diagram_content({}, [])
    one = diagram_content({"lifeline": [{"id": "a"}]}, [])

    offered = palette_offer(empty, sequence.structure, "note")
    assert isinstance(offered, Disabled)
    assert offered.prerequisite is not None and offered.prerequisite.kind == "lifeline"
    assert isinstance(palette_offer(one, sequence.structure, "note"), Enabled)
    assert "note" not in placement_offers(empty, sequence.structure, None)
