"""A picture's relations are drawn in the notation their types declare, corrected after PlantUML where it cannot.

PlantUML draws serving and triggering with one arrowhead, flow and influence with one, and assignment without its
ball. The correction replaces a relation's line ends and dash style from its declared notation, and nothing else.

The round trip is the pair: what the correction draws, the reader of a rendered picture reads back as the notation
it drew. It is stated over every notation the vocabulary permits, not only the ones the catalogue declares today,
and from both directions a line may be drawn in.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import get_args

import pytest

from src.application.modeling.diagram_relation_notation import notated_relations
from src.domain.artifact_id import stable_id
from src.domain.diagrams.layout.drawn_notation import NotatedRelation, notation_drawn
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.ontology_representation.relation_notation import (
    EndMarker,
    LineStyle,
    RelationNotation,
    parse_relation_notation,
)
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.rendering.laid_out_rendering import Finishing, finished_picture
from src.infrastructure.rendering.layout.notation_correction import with_declared_notation
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.layout.relation_identities import relation_keys_by_index
from src.infrastructure.rendering.puml_runtime import render_puml_bytes, render_puml_svg
from tests.support.rendered_pictures import plantuml_available

#: PlantUML's picture of `A --> B` between two rectangles, as it draws it: one solid line, one filled arrowhead.
_DRAWN = (
    '<?xml version="1.0" encoding="us-ascii" standalone="no"?>'
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" contentStyleType="text/css"'
    ' data-diagram-type="DESCRIPTION" height="160px" preserveAspectRatio="none" style="width:60px;height:160px;"'
    ' version="1.1" viewBox="0 0 60 160" width="60px" zoomAndPan="magnify"><defs/><g>'
    '<g class="entity" data-qualified-name="A" data-source-line="2" id="ent0002">'
    '<rect fill="#F1F1F1" height="36" style="stroke:#181818;stroke-width:0.5;" width="40" x="10" y="7"/>'
    '<text fill="#000000" font-family="sans-serif" font-size="14" lengthAdjust="spacing" textLength="10" x="25"'
    ' y="30">A</text></g>'
    '<g class="entity" data-qualified-name="B" data-source-line="3" id="ent0003">'
    '<rect fill="#F1F1F1" height="36" style="stroke:#181818;stroke-width:0.5;" width="40" x="10" y="113"/>'
    '<text fill="#000000" font-family="sans-serif" font-size="14" lengthAdjust="spacing" textLength="10" x="25"'
    ' y="136">B</text></g>'
    '<g class="link" data-entity-1="ent0002" data-entity-2="ent0003" data-link-type="dependency"'
    ' data-source-line="4" id="lnk4"><path d="M30,43.24 C30,60.2 30,85.95 30,107.13" fill="none" id="A-to-B"'
    ' style="stroke:#181818;stroke-width:1;"/>'
    '<polygon fill="#181818" points="30,113.13,34,104.13,30,108.13,26,104.13,30,113.13"'
    ' style="stroke:#181818;stroke-width:1;"/></g>'
    '</g></svg>'
)

_EVERY_NOTATION = [
    RelationNotation(line, source, target)
    for line, source, target in itertools.product(get_args(LineStyle), get_args(EndMarker), get_args(EndMarker))
]


def _read(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture
    return picture


def _read_back(svg: str, ends: tuple[str, str]) -> RelationNotation | None:
    picture = _read(svg)
    ((index, drawn_as),) = relation_keys_by_index(picture, {"r": ends}).items()
    return notation_drawn(picture.relations[index], turned=drawn_as.turned)


@pytest.mark.parametrize("ends", [("A", "B"), ("B", "A")], ids=["drawn-source-first", "drawn-target-first"])
@pytest.mark.parametrize("notation", _EVERY_NOTATION, ids=lambda n: f"{n.line}-{n.source}-{n.target}")
def test_what_the_correction_draws_reads_back_as_the_notation_it_drew(
    notation: RelationNotation, ends: tuple[str, str]
) -> None:
    corrected, warnings = with_declared_notation(_DRAWN, {"r": NotatedRelation(ends, notation)})

    assert warnings == []
    assert _read_back(corrected, ends) == notation


def test_every_notation_the_catalogue_declares_survives_the_round_trip() -> None:
    declared = process_runtime_catalogs().connections.all_relation_notations()
    assert declared, "the catalogue declares no relation notation"
    for conn_type, raw in declared.items():
        notation = parse_relation_notation(raw)
        corrected, _ = with_declared_notation(_DRAWN, {conn_type: NotatedRelation(("A", "B"), notation)})
        assert _read_back(corrected, ("A", "B")) == notation, conn_type


def test_plantuml_s_own_arrowhead_reads_as_a_solid_line_with_a_filled_arrow() -> None:
    assert _read_back(_DRAWN, ("A", "B")) == RelationNotation("solid", "none", "filled-arrow")


def test_a_relation_already_drawn_in_its_notation_leaves_the_picture_byte_for_byte() -> None:
    triggering = NotatedRelation(("A", "B"), RelationNotation("solid", "none", "filled-arrow"))

    assert with_declared_notation(_DRAWN, {"r": triggering}) == (_DRAWN, [])


def test_the_correction_moves_only_the_line_s_two_end_points() -> None:
    serving = NotatedRelation(("A", "B"), RelationNotation("dashed", "ball", "open-arrow"))

    before, after = _read(_DRAWN).relations[0], _read(with_declared_notation(_DRAWN, {"r": serving})[0]).relations[0]

    assert after.path[1:-1] == before.path[1:-1]
    assert after.ends == before.ends and after.words == before.words
    assert _read(_DRAWN).elements == _read(with_declared_notation(_DRAWN, {"r": serving})[0]).elements


def test_a_picture_it_cannot_read_is_left_as_drawn_with_a_warning() -> None:
    serving = NotatedRelation(("A", "B"), RelationNotation("solid", "none", "open-arrow"))
    unreadable = _DRAWN.replace('data-diagram-type="DESCRIPTION"', 'data-diagram-type="DESCRIPTION" ').replace(
        '<g class="link"', '<g class="mystery"')

    picture, warnings = with_declared_notation(unreadable, {"r": serving})

    assert picture == unreadable
    assert len(warnings) == 1 and "could not be read" in warnings[0]


def test_nothing_stated_reads_nothing() -> None:
    assert with_declared_notation("not even xml", {}) == ("not even xml", [])


def test_a_finished_picture_is_corrected_before_any_layout_is_applied() -> None:
    serving = NotatedRelation(("A", "B"), RelationNotation("solid", "none", "open-arrow"))

    picture, warnings = finished_picture(_DRAWN, Finishing(notated={"r": serving}))

    assert warnings == []
    assert _read_back(picture, ("A", "B")) == serving.notation


class TestWhichDiagramsAreFinished:
    """The diagram type says whether its relations are drawn in their declared notation."""

    def test_an_archimate_view_is_and_a_c4_view_is_not(self) -> None:
        ontology = process_runtime_catalogs().ontology

        assert ontology.finishes_relation_notation("archimate-layered")
        assert ontology.finishes_relation_notation("archimate-motivation")
        assert not ontology.finishes_relation_notation("c4-container")
        assert not ontology.finishes_relation_notation("no-such-type")

    def test_the_catalogue_answers_what_the_module_declares(self) -> None:
        catalogs = process_runtime_catalogs()
        for module in catalogs.module_catalog.all_diagram_types().values():
            assert catalogs.ontology.finishes_relation_notation(str(module.name)) is module.finishes_relation_notation

    def test_an_archimate_view_states_each_relation_with_its_drawn_ends_and_declared_notation(self) -> None:
        catalogs = process_runtime_catalogs()
        source, target = "APP@1712870400.xVrBYD.order-system", "SRV@1712870400.Qr8St8.order-service"
        frontmatter: dict[str, object] = {
            "diagram-type": "archimate-application",
            "entity-ids-used": [source, target],
            "connection-ids-used": [f"{source}---{target}@@archimate-serving"],
        }

        stated = {stable_id(source): "APP_xVrBYD", stable_id(target): "SRV_Qr8St8"}.get
        (relation,) = notated_relations(
            frontmatter, catalogs.ontology, catalogs.connections.relation_notation, stated,
        ).values()

        assert relation.notation == RelationNotation("solid", "none", "open-arrow")
        assert relation.ends == ("APP_xVrBYD", "SRV_Qr8St8")
        assert notated_relations(
            {**frontmatter, "diagram-type": "c4-container"}, catalogs.ontology, catalogs.connections.relation_notation,
            stated,
        ) == {}


_TWO_ALIKE = "@startuml\nrectangle A\nrectangle B\nrectangle C\nA --> B\nA --> C\n@enduml\n"


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_serving_and_triggering_no_longer_look_alike_on_an_automatic_picture(tmp_path: Path) -> None:
    """The defect: PlantUML spells both `-->`, so the two relations were one picture. Drawn twice, so the second
    picture is PlantUML's kept one (`plantuml_pictures`) — finished all the same."""
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
    serving = NotatedRelation(("A", "B"), RelationNotation("solid", "none", "open-arrow"))
    triggering = NotatedRelation(("A", "C"), RelationNotation("solid", "none", "filled-arrow"))
    finishing = Finishing(notated={"serving": serving, "triggering": triggering})

    for _drawing in range(2):
        svg, warnings = render_puml_svg(_TWO_ALIKE, tmp_path, None, finishing=finishing)
        assert svg is not None and warnings == []
        assert _read_back(svg, serving.ends) == serving.notation
        assert _read_back(svg, triggering.ends) == triggering.notation
    png, media_type, _warnings = render_puml_bytes(_TWO_ALIKE, tmp_path, "png", None, finishing=finishing)
    assert media_type == "image/png" and png is not None and png.startswith(b"\x89PNG")
