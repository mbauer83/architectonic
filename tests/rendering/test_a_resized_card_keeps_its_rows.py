"""A data-type card resized by a layout keeps its compartments (DT-28).

A class card is a heading over rows divided by lines across it. Resizing one as an element — its text set again as
one centred label — ran its rows into each other and left the dividing lines at the old width. A card resized keeps
each row where it was set against its left side, its heading centred, its dividing lines across the new width, and
is never drawn smaller than the renderer drew it.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.application.modeling.diagram_identities import aliases_stated_in
from src.application.modeling.diagram_layout_statement import joined_to_its_picture
from src.diagram_types.datatype.renderer import DatatypePumlRenderer
from src.domain.diagrams.layout.layout_block import Layout, Placed
from src.domain.diagrams.layout.rendered_picture import MeasuredWord, RenderedPicture
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.rendering.layout.composer import Composed, compose
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_ENTITIES: dict[str, Any] = {"classifier": [
    {"id": "doc", "label": "Document", "classifier_kind": "class",
     "attributes": [{"id": "d1", "name": "path", "type": "String"}, {"id": "d2", "name": "kind", "type": "String"}]},
]}


@pytest.fixture(scope="module")
def drawn(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], str]:
    root = tmp_path_factory.mktemp("card")
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    body = DatatypePumlRenderer({}).render_body("Card", [], [], "datatype", root, diagram_entities=_ENTITIES,
                                                diagram_connections=[])
    svg, warnings = render_puml_svg(body, root, "datatype")
    assert svg is not None, warnings
    return {"diagram-type": "datatype", "diagram-entities": _ENTITIES, "connections": []}, svg


def _read(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture
    return picture


def _resized(drawn: tuple[dict[str, Any], str], placed: Placed) -> RenderedPicture:
    frontmatter, svg = drawn
    joined = joined_to_its_picture(
        frontmatter, Layout(elements={"doc": placed}), process_runtime_catalogs().ontology, aliases_stated_in(),
    )
    made = compose(svg, joined)
    assert isinstance(made, Composed), made
    composed = made.svg
    return _read(composed)


def _word(words: tuple[MeasuredWord, ...], text: str) -> MeasuredWord:
    return next(word for word in words if word.text == text)


def test_a_wider_card_keeps_its_rows_at_its_left_and_its_name_centred(drawn: tuple[dict[str, Any], str]) -> None:
    before = _read(drawn[1]).elements["_doc"]
    was = before.extent
    left, top = round(was.left) + 100, round(was.top) + 50

    after = _resized(drawn, Placed(left, top, round(was.width) + 120, round(was.height) + 40)).elements["_doc"]

    assert (round(after.extent.left), round(after.extent.top)) == (left, top)
    assert round(after.extent.width) == round(was.width) + 120
    row_before, row_after = _word(before.words, "path"), _word(after.words, "path")
    assert row_after.start.x - after.extent.left == pytest.approx(row_before.start.x - was.left, abs=0.01)
    assert row_after.start.y - after.extent.top == pytest.approx(row_before.start.y - was.top, abs=0.01)
    name_before, name_after = _word(before.words, "Document"), _word(after.words, "Document")
    grown = after.extent.width - was.width
    assert name_after.start.x - after.extent.left == pytest.approx(name_before.start.x - was.left + grown / 2, abs=0.01)


def test_a_card_is_never_drawn_smaller_than_its_rows_need(drawn: tuple[dict[str, Any], str]) -> None:
    was = _read(drawn[1]).elements["_doc"].extent

    after = _resized(drawn, Placed(round(was.left), round(was.top), 20, 10)).elements["_doc"].extent

    assert after.width >= was.width - 0.5 and after.height >= was.height - 0.5
