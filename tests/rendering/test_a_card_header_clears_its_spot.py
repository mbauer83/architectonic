"""A data-type card's header is drawn clear of its spot (B176.4b).

PlantUML sets a stereotype that is its header's widest line a pixel from the circled letter, so «primitive»
over a short name read as touching the spot. The data-type type finishes its picture after PlantUML
(`_spot_clearance`): every header line on the spot's rows starts as far from it as PlantUML sets the name,
inside the card. Over PlantUML's real picture, and over the path every stored picture takes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

import pytest

from src.application.modeling.diagram_identities import aliases_stated_in
from src.diagram_types.datatype._spot_clearance import CLEARANCE, stereotypes_clear_of_spots
from src.diagram_types.datatype.renderer import DatatypePumlRenderer
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.rendering.laid_out_rendering import finishing_of
from src.infrastructure.rendering.layout._svg_drawing import numbers_of, outline_extent, tag_of
from src.infrastructure.rendering.layout.plantuml_svg_reader import RenderedDrawing, read_rendered_drawing
from src.infrastructure.rendering.layout.svg_markup import drawn_extent
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

#: What a stored coordinate may differ by after being written to four places.
_WRITTEN = 0.001


def _body(*classifiers: dict[str, Any]) -> str:
    return DatatypePumlRenderer({}).render_body(
        "Model", [], [], "datatype", Path("/tmp"), diagram_entities={"classifier": list(classifiers)},
        diagram_connections=[],
    )


_SHORT_PRIMITIVE = {"id": "artifact_id", "label": "ArtifactId", "classifier_kind": "primitive"}
_SHORT_DATATYPE = {"id": "money", "label": "Money", "classifier_kind": "datatype"}
_LONG_PRIMITIVE = {"id": "long", "label": "AVeryLongPrimitiveNameIndeed", "classifier_kind": "primitive"}


def _drawn(svg: str) -> RenderedDrawing:
    drawing = read_rendered_drawing(svg)
    assert isinstance(drawing, RenderedDrawing), drawing
    return drawing


def _plantuml_picture(tmp_path: Path, *classifiers: dict[str, Any]) -> str:
    from src.infrastructure.rendering.puml_runtime import render_puml_svg  # noqa: PLC0415

    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True, exist_ok=True)
    svg, warnings = render_puml_svg(_body(*classifiers), tmp_path, "datatype")
    assert svg is not None, warnings
    return svg


def _children(group: Element, tag: str) -> list[Element]:
    return [child for child in group if tag_of(child) == tag]


def _header_gaps(svg: str) -> list[tuple[float, float]]:
    """For each header line beside a card's spot: how far it starts from the spot, and ends from the card's edge."""
    gaps: list[tuple[float, float]] = []
    for card in _drawn(svg).shapes.values():
        frame, spot = outline_extent(_children(card, "rect")[0]), outline_extent(_children(card, "ellipse")[0])
        for text in _children(card, "text"):
            extent = drawn_extent(text)
            if extent is not None and extent.top < spot.bottom and extent.bottom > spot.top:
                x, width = numbers_of(text, "x", "textLength")
                gaps.append((x - spot.right, frame.right - (x + width)))
    return gaps


def _clear(gaps: list[tuple[float, float]]) -> bool:
    return all(start >= CLEARANCE - _WRITTEN and end >= CLEARANCE - _WRITTEN for start, end in gaps)


def _outlines(svg: str) -> list[dict[str, str]]:
    return [
        dict(child.attrib) for card in _drawn(svg).shapes.values() for child in card if tag_of(child) != "text"
    ]


class TestTheFinishedPicture:
    def test_plantuml_sets_a_short_card_s_stereotype_against_its_spot(self, tmp_path: Path) -> None:
        """What is being finished: if PlantUML ever stops doing it, the finish has nothing left to do."""
        gaps = _header_gaps(_plantuml_picture(tmp_path, _SHORT_PRIMITIVE))

        assert not _clear(gaps), gaps

    def test_every_header_line_is_clear_of_its_spot_and_inside_its_card(self, tmp_path: Path) -> None:
        drawn = _plantuml_picture(tmp_path, _SHORT_PRIMITIVE, _SHORT_DATATYPE, _LONG_PRIMITIVE)

        finished, warnings = stereotypes_clear_of_spots(drawn)

        assert warnings == []
        gaps = _header_gaps(finished)
        assert len(gaps) >= 6, "a stereotype and a name beside each of three spots"
        assert _clear(gaps), gaps

    def test_no_card_spot_or_line_is_moved(self, tmp_path: Path) -> None:
        drawn = _plantuml_picture(tmp_path, _SHORT_PRIMITIVE, _SHORT_DATATYPE)

        finished, _warnings = stereotypes_clear_of_spots(drawn)

        assert finished != drawn
        assert _outlines(finished) == _outlines(drawn)

    def test_a_picture_no_card_of_which_needs_it_is_handed_back_as_drawn(self, tmp_path: Path) -> None:
        drawn = _plantuml_picture(tmp_path, _LONG_PRIMITIVE)

        assert stereotypes_clear_of_spots(drawn) == (drawn, [])

    def test_a_picture_that_cannot_be_read_is_drawn_as_plantuml_drew_it_with_a_warning(self) -> None:
        unreadable = "<svg xmlns='http://www.w3.org/2000/svg'><g><text>no</text></g></svg>"

        picture, warnings = stereotypes_clear_of_spots(unreadable)

        assert picture == unreadable
        assert len(warnings) == 1 and "could not be read" in warnings[0]


class TestEveryPathFinishesIt:
    def test_the_data_type_type_finishes_its_pictures_and_an_archimate_view_does_not(self) -> None:
        ontology = process_runtime_catalogs().ontology

        assert ontology.picture_finish("datatype") is stereotypes_clear_of_spots
        assert ontology.picture_finish("archimate-layered") is None
        assert ontology.picture_finish("no-such-type") is None

    def test_a_stored_data_type_diagram_is_drawn_with_its_headers_clear(self, tmp_path: Path) -> None:
        from src.infrastructure.rendering.puml_runtime import render_puml_svg  # noqa: PLC0415

        finishing = finishing_of({"diagram-type": "datatype"}, process_runtime_catalogs(), aliases_stated_in())
        (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
        svg, warnings = render_puml_svg(_body(_SHORT_PRIMITIVE), tmp_path, "datatype", finishing=finishing)

        assert svg is not None, warnings
        assert _clear(_header_gaps(svg))
