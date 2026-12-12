"""A part drawn with the whole that composes it is nested in that whole, not in an automatic type box (#61).

The owner's decision of 2026-12-12 for automatic boxes: where a composition or aggregation is drawn, the part
sits inside its whole even when an automatic type box or layer box would hold it; the automatic box holds only
what nothing on the diagram composes. A grouping that lists its members still holds them, and the relation is
drawn as an arrow.

Asserted on the body every surface draws from: the stored SVG, the laid-out picture read from it and the canvas
all take their boxes from it.
"""

from __future__ import annotations

import re
import warnings

from src.infrastructure.rendering.diagram_builder import generate_puml_body
from tests.support.archimate_scenes import DIAGRAM_TYPE, connection, entity

_PROCESS = entity("p1", "business-process", "Handle Claim")
_COMPOSED = (entity("f1", "business-function", "Assess"), entity("f2", "business-function", "Pay"))
_LOOSE = (entity("f3", "business-function", "Archive"), entity("f4", "business-function", "Audit"))
_WHOLE_APP = entity("a1", "application-component", "Claims App")
_PART_APP = entity("a2", "application-component", "Billing App")
_OTHER_APP = entity("a3", "application-component", "Ledger")
_ENTITIES = [_PROCESS, *_COMPOSED, *_LOOSE, _WHOLE_APP, _PART_APP, _OTHER_APP]
_CONNECTIONS = [
    *(connection(_PROCESS, "composition", part) for part in _COMPOSED),
    connection(_WHOLE_APP, "aggregation", _PART_APP),
    connection(_OTHER_APP, "serving", _LOOSE[0]),
]


def _body(**statements: object) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return generate_puml_body(
            "Composition and type boxes", list(_ENTITIES), list(_CONNECTIONS), diagram_type=DIAGRAM_TYPE,
            **statements,  # type: ignore[arg-type]
        )


def _held_by(body: str) -> dict[str, str]:
    """Each alias declared in *body*, and the alias of the box or element it is declared inside."""
    held: dict[str, str] = {}
    around: list[str] = []
    for line in body.splitlines():
        if declared := re.search(r" as (\w+)", line):
            if around:
                held[declared.group(1)] = around[-1]
            if line.rstrip().endswith("{"):
                around.append(declared.group(1))
        elif line.strip() == "}" and around:
            around.pop()
    return held


def test_a_composed_part_is_nested_in_its_whole_and_not_in_its_automatic_type_box() -> None:
    held = _held_by(_body(rendering_options={"layer_boxes": "automatic", "type_boxes": "automatic"}))

    for part in _COMPOSED:
        assert held[part.display_alias] == _PROCESS.display_alias
    assert held[_PART_APP.display_alias] == _WHOLE_APP.display_alias


def test_the_automatic_type_box_holds_only_what_nothing_on_the_diagram_composes() -> None:
    held = _held_by(_body(rendering_options={"layer_boxes": "automatic", "type_boxes": "automatic"}))

    loose = {held[one.display_alias] for one in _LOOSE}
    assert len(loose) == 1 and next(iter(loose)).startswith("GRPT_"), "the two loose functions share a type box"
    assert not {held[part.display_alias] for part in _COMPOSED} & loose


def test_a_grouping_that_lists_a_composed_part_still_holds_it_and_draws_the_composition_as_an_arrow() -> None:
    listed = _COMPOSED[0]
    body = _body(authored_groupings=[{"id": "g-rev001", "label": "Under Review", "entity-ids": [listed.artifact_id]}])
    held = _held_by(body)

    assert held[listed.display_alias] != _PROCESS.display_alias
    assert held[_COMPOSED[1].display_alias] == _PROCESS.display_alias
    assert re.search(rf"{_PROCESS.display_alias} \S+ {listed.display_alias}", body), "the composition is an arrow"
