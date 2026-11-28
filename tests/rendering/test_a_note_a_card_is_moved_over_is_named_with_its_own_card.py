"""A card moved over a note on a data-type session's picture is a breach Check layout names (DT-28, CC-L3).

PlantUML draws a note against the card it belongs to — a composite key, a generalization set. No record draws the
note, so a breach that named only records would name the card moved over it and say nothing of the note it covers
or the card the note belongs to. The breach names both cards, and where the note is drawn, so the canvas can mark
the note itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.datatype.renderer import DatatypePumlRenderer
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_reconciliation import LayoutChange
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from src.infrastructure.session_picture import SessionPicture, drawn_with_layout
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_ENTITIES: dict[str, Any] = {
    "classifier": [
        {"id": "doc", "label": "Document", "classifier_kind": "class",
         "attributes": [{"id": "d1", "name": "path", "type": "String"}, {"id": "d2", "name": "kind", "type": "String"}],
         "unique_keys": [{"name": "where", "attribute_ids": ["d1", "d2"]}]},
        {"id": "tag", "label": "Tag", "classifier_kind": "class"},
    ],
}
_LINES: list[dict[str, object]] = [
    {"id": "a1", "conn_type": "dt-association", "source": "doc", "target": "tag"},
]


@pytest.fixture(scope="module")
def session(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], str, Path]:
    root = tmp_path_factory.mktemp("noted")
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    body = DatatypePumlRenderer({}).render_body(
        "Noted", [], [], "datatype", root, diagram_entities=_ENTITIES, diagram_connections=_LINES,
    )
    frontmatter = {"diagram-type": "datatype", "diagram-entities": _ENTITIES, "connections": _LINES}
    return frontmatter, body, root


def _drawn(session: tuple[dict[str, Any], str, Path], patch: dict[str, Any]) -> SessionPicture:
    frontmatter, body, root = session
    return drawn_with_layout(
        frontmatter, frontmatter, body, LayoutChange(patch), repo_root=root,
        ontology=process_runtime_catalogs().ontology, diagram_type="datatype",
    )


def _picture(svg: str | None) -> RenderedPicture:
    assert svg is not None
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture
    return picture


def test_a_card_moved_over_a_note_names_the_note_s_card_and_where_the_note_is(
    session: tuple[dict[str, Any], str, Path],
) -> None:
    frontmatter, body, root = session
    plantuml, _ = render_puml_svg(body, root, "datatype")
    before = _picture(plantuml)
    note = next(alias for alias in before.elements if alias.startswith("GMN"))
    covered = before.elements[note].extent

    drawn = _drawn(session, {"elements": {"tag": {"value": {"x": round(covered.left) + 4,
                                                             "y": round(covered.top) + 2}}}})

    assert drawn.laid_out, drawn.warnings
    over = [one for one in drawn.breaches if one.defect == "two shapes drawn over each other"]
    assert over, drawn.breaches
    assert {"doc", "tag"} <= set(over[0].nodes), over[0]
    now = _picture(drawn.svg).elements[note].extent
    assert [round(side) for side in (now.left, now.top, now.right, now.bottom)] in [
        [round(side) for side in (area.left, area.top, area.right, area.bottom)] for area in over[0].areas
    ], over[0].areas
