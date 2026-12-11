"""A data-type diagram's picture is read whole and drawn again from a layout (DT-28).

The round trip the project asks of a syntax it both writes and reads: the data-type renderer declares each card,
package and n-ary diamond under an alias (`drawn_shape_aliases`), PlantUML draws a *class* picture of it — rows with
visibility marks inside each card, a diamond and the point an association class meets its association loose in the
layer, multiplicities and role names at each end of a line — and the layout reader must find every one of them
under that alias, so a layout keyed by record id places exactly what it names. Held over the fixture with every kind
the ontology declares (`tests/fixtures/datatype_picture.json`), which its own test holds to the renderer.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.modeling.diagram_identities import aliases_stated_in
from src.application.modeling.diagram_layout_statement import joined_to_its_picture
from src.diagram_types.datatype._relations import drawn_shape_aliases
from src.diagram_types.datatype.renderer import DatatypePumlRenderer
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.layout_block import EndTextOffset, Layout, Placed, Route
from src.domain.diagrams.layout.rendered_picture import RenderedPicture, text_of
from src.domain.diagrams.layout.text_clearance import text_extent
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.rendering.layout.composer import Composed, compose
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "datatype_picture.json"


@pytest.fixture(scope="module")
def drawn() -> dict[str, Any]:
    return json.loads(_FIXTURE.read_text(encoding="utf-8"))


def _frontmatter(drawn: dict[str, Any]) -> dict[str, Any]:
    entities = {key: value for key, value in drawn["diagram_entities"].items() if key != "_connections"}
    return {"diagram-type": "datatype", "diagram-entities": entities,
            "connections": drawn["diagram_entities"]["_connections"]}


def _read(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), f"not readable: {picture.met}"
    return picture


def test_every_card_package_and_diamond_is_read_under_the_alias_it_is_declared_with(drawn: dict[str, Any]) -> None:
    picture = _read(drawn["svg"])
    declared = drawn_shape_aliases(_frontmatter(drawn)["diagram-entities"])

    drawn_aliases = {*picture.elements, *picture.boxes}
    assert set(declared.values()) <= drawn_aliases, set(declared.values()) - drawn_aliases
    assert picture.extent_of(declared["nary"]) is not None
    assert picture.elements[declared["art"]].inside == declared["core"]


def test_the_texts_at_a_line_s_ends_are_told_from_its_label(drawn: dict[str, Any]) -> None:
    picture = _read(drawn["svg"])
    status = next(relation for relation in picture.relations if "_st" in relation.ends)

    ends = dict(zip(status.ends, (text_of(words) for words in status.end_words), strict=True))
    assert ends["_st"] == "status"
    assert status.label == ""


def test_the_layout_joins_every_card_by_its_record_id(drawn: dict[str, Any]) -> None:
    frontmatter = _frontmatter(drawn)
    joined = joined_to_its_picture(frontmatter, Layout(), process_runtime_catalogs().ontology, aliases_stated_in())

    assert joined.instance_by_alias["_art"] == "art"
    assert joined.instance_by_alias["_nary"] == "nary"
    assert joined.relations["c1"] == ("_dia", "_fm")


def _moved(drawn: dict[str, Any], record: str, x: int, y: int) -> RenderedPicture:
    layout = Layout(elements={record: Placed(x, y)})
    joined = joined_to_its_picture(
        _frontmatter(drawn), layout, process_runtime_catalogs().ontology, aliases_stated_in(),
    )
    made = compose(drawn["svg"], joined)
    assert isinstance(made, Composed), made
    composed = made.svg
    return _read(composed)


def test_a_moved_card_is_drawn_where_its_layout_places_it(drawn: dict[str, Any]) -> None:
    picture = _moved(drawn, "st", 900, 40)

    extent = picture.extent_of("_st")
    assert extent is not None and (round(extent.left), round(extent.top)) == (900, 40)


def test_a_role_name_goes_with_its_end_when_the_card_moves(drawn: dict[str, Any]) -> None:
    picture = _moved(drawn, "st", 900, 40)
    status = next(relation for relation in picture.relations if "_st" in relation.ends)
    card = picture.extent_of("_st")
    words = status.end_words[status.ends.index("_st")]

    text = text_extent(words)
    assert card is not None and text is not None
    assert text_of(words) == "status"
    near = Extent(card.left - 80, card.top - 80, card.right + 80, card.bottom + 80)
    assert near.encloses(text), (text, card)
    assert not card.encloses(text)


_NOTED: dict[str, Any] = {
    "classifier": [
        {"id": "doc", "label": "Document", "classifier_kind": "class",
         "attributes": [{"id": "d1", "name": "path", "type": "String"}, {"id": "d2", "name": "kind", "type": "String"}],
         "unique_keys": [{"name": "where", "attribute_ids": ["d1", "d2"]}]},
        {"id": "tag", "label": "Tag", "classifier_kind": "class"},
        {"id": "use", "label": "Use", "classifier_kind": "class", "association_class_of": "a1"},
    ],
}
_NOTED_LINES: list[dict[str, object]] = [
    {"id": "a1", "conn_type": "dt-association", "source": "doc", "target": "tag", "src_multiplicity": "1",
     "tgt_multiplicity": "*"},
]


@pytest.fixture(scope="module")
def noted(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    if not plantuml_available():
        pytest.skip("plantuml.jar not found")
    root = tmp_path_factory.mktemp("noted")
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    body = DatatypePumlRenderer({}).render_body(
        "Noted", [], [], "datatype", root, diagram_entities=_NOTED, diagram_connections=_NOTED_LINES,
    )
    svg, warnings = render_puml_svg(body, root, "datatype")
    assert svg is not None, warnings
    return {"svg": svg, "diagram_entities": {**_NOTED, "_connections": _NOTED_LINES}}


def test_a_note_against_a_card_goes_with_it(noted: dict[str, Any]) -> None:
    before = _read(noted["svg"])
    notes = [alias for alias in before.elements if alias.startswith("GMN")]
    assert notes, "a composite unique key is drawn as a note against its card"
    was, card_was = before.elements[notes[0]].extent, before.elements["_doc"].extent

    after = _moved(noted, "doc", round(card_was.left) + 300, round(card_was.top) + 200)

    now = after.elements[notes[0]].extent
    assert (round(now.left - was.left), round(now.top - was.top)) == (300, 200)


def test_the_point_an_association_class_meets_its_line_is_read_and_stays(noted: dict[str, Any]) -> None:
    before = _read(noted["svg"])
    points = [alias for alias in before.elements if alias.startswith("apoint")]
    assert len(points) == 1

    after = _moved(noted, "tag", 700, 300)

    assert after.extent_of(points[0]) == before.extent_of(points[0])


def test_the_text_at_an_end_is_set_where_its_route_puts_it(drawn: dict[str, Any]) -> None:
    frontmatter = _frontmatter(drawn)
    ontology = process_runtime_catalogs().ontology
    key, (source, _target) = next(
        (key, ends)
        for key, ends in joined_to_its_picture(frontmatter, Layout(), ontology, aliases_stated_in()).relations.items()
        if "_st" in ends
    )

    def status_text(route: Route) -> Extent:
        layout = Layout(elements={"st": Placed(900, 40)}, relations={key: route})
        made = compose(drawn["svg"], joined_to_its_picture(frontmatter, layout, ontology, aliases_stated_in()))
        assert isinstance(made, Composed), made
        composed = made.svg
        relation = next(one for one in _read(composed).relations if "_st" in one.ends)
        text = text_extent(relation.end_words[relation.ends.index("_st")])
        assert text is not None
        return text

    offset = EndTextOffset(12, -9)
    after = status_text(Route(source_text=offset) if source == "_st" else Route(target_text=offset))
    before = status_text(Route())

    assert (round(after.left - before.left), round(after.top - before.top)) == (12, -9)
