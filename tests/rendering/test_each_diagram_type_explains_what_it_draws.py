"""A legend for every diagram type that draws marks a reader may not know, and only for the marks it draws.

The reading lens's legend checkbox was ArchiMate's alone: the generic lens code built ArchiMate's rows for
every body, so a data-type, activity or sequence diagram was offered nothing, and two C4 views were offered
a legend whose text C4-PlantUML's own skin made white on transparent. Each type now answers for itself
(`DiagramTypeModule.reading_legend`), asked through the ontology catalogue by both the surface that offers
the control and the one that draws the legend.

What is held here, per type: the rows name exactly the kinds the diagram draws — a kind it declares and
does not draw has no row — and the legend renders in PlantUML. ArchiMate's legend is held unchanged by the
tests beside its row builders, and here by the routed answer equalling the composition they pin.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from src.application.artifacts.parsing import extract_declared_puml_aliases
from src.application.viewpoints.diagram_reading_lens import ElementKindColouring, ReadingLens
from src.domain.diagrams.legend import NO_LEGEND, DiagramLegend, DrawnDiagram
from src.infrastructure.diagram_type_registry import get_diagram_type
from src.infrastructure.picture_reading.reading_legend import body_with_legend, legend_of
from src.infrastructure.rendering._archimate_includes import ArchimateDeclarations
from src.infrastructure.rendering.diagram_legend_for_reading import archimate_reading_legend, body_with_reading_legend
from src.infrastructure.rendering.diagram_notation_in_use import notation_in_use
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available
from tests.support.typed_table_documents import runtime_catalogs

_LEGEND = ReadingLens(legend=True)


def _drawn(
    repo: Path, body: str = "@startuml\n@enduml\n", *, entities: Mapping[str, object] | None = None,
    connections: tuple[Mapping[str, object], ...] = (), placed: tuple[tuple[str, str, str], ...] = (),
    lens: ReadingLens = _LEGEND,
) -> DrawnDiagram:
    return DrawnDiagram(
        authored=body, shown=body, repo_root=repo, declared_aliases=frozenset(extract_declared_puml_aliases(body)),
        diagram_entities=dict(entities or {}),
        diagram_connections=connections, placed_connections=placed,
        relation_notations=runtime_catalogs().connections.all_relation_notations(),
        kinds_muted=lens.element_kind_colouring is ElementKindColouring.MUTED and bool(lens.colour_by),
    )


def _meanings(legend: DiagramLegend) -> dict[str, set[str]]:
    """Each section's meanings, keyed by what its heading says the marks stand for."""
    sections: dict[str, set[str]] = {}
    current = ""
    for row in legend.rows:
        if row.heading:
            current = row.cells[1].text
            sections[current] = set()
        else:
            sections[current].update(part.strip() for part in row.cells[1].text.split(","))
    return sections


def _rendered(body: str, repo: Path, diagram_type: str) -> str:
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True, exist_ok=True)
    svg, warnings = render_puml_svg(body, repo, diagram_type)
    assert svg is not None, warnings
    return svg


# ── data type ────────────────────────────────────────────────────────────────

_CLASSIFIERS = {
    "classifier": [
        {"id": "CLF@1.a.order", "label": "Order", "classifier_kind": "class"},
        {"id": "CLF@1.b.money", "label": "Money", "classifier_kind": "datatype"},
        {"id": "CLF@1.c.item", "label": "Item", "classifier_kind": "class", "is_abstract": True},
    ],
}
_DT_CONNECTIONS = (
    {"id": "c1", "conn_type": "dt-composition", "source": "CLF@1.a.order", "target": "CLF@1.c.item"},
    {"id": "c2", "conn_type": "dt-dependency", "source": "CLF@1.a.order", "target": "CLF@1.b.money"},
)


class TestADataTypeDiagram:
    def test_lists_exactly_the_classifier_kinds_and_relations_it_draws(self, tmp_path: Path) -> None:
        legend = get_diagram_type("datatype").reading_legend(
            _drawn(tmp_path, entities=_CLASSIFIERS, connections=_DT_CONNECTIONS)
        )
        assert _meanings(legend) == {
            "classifier kind": {"Class", "Datatype", "Abstract Class"},
            "relationship": {"Composition", "Dependency"},
        }

    def test_a_spot_is_the_one_the_box_carries(self, tmp_path: Path) -> None:
        legend = get_diagram_type("datatype").reading_legend(_drawn(tmp_path, entities=_CLASSIFIERS))
        spots = {row.cells[1].text: (row.cells[0].text, row.cells[0].fill) for row in legend.rows if not row.heading}
        assert spots == {"Class": ("C", "#ADD1B2"), "Datatype": ("D", "#B4A7E5"), "Abstract Class": ("A", "#A9DCDF")}

    def test_a_diagram_drawing_nothing_explains_nothing(self, tmp_path: Path) -> None:
        assert get_diagram_type("datatype").reading_legend(_drawn(tmp_path)) == NO_LEGEND

    @pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
    def test_its_legend_is_drawn(self, tmp_path: Path) -> None:
        module = get_diagram_type("datatype")
        body = module.renderer.render_body(
            "Orders", [], [], "datatype", tmp_path, diagram_entities=_CLASSIFIERS,
            diagram_connections=[dict(c) for c in _DT_CONNECTIONS],
        )
        drawn = _drawn(tmp_path, body, entities=_CLASSIFIERS, connections=_DT_CONNECTIONS)
        svg = _rendered(body_with_legend(body, module.reading_legend(drawn), lens=_LEGEND), tmp_path, "datatype")
        assert "classifier kind" in svg and "Composition" in svg


# ── sequence ─────────────────────────────────────────────────────────────────

_SEQUENCE = {
    "lifeline": [
        {"id": "u", "label": "User", "participant_type": "actor"},
        {"id": "s", "label": "Store", "participant_type": "database"},
    ],
    "message": [
        {"id": "m1", "label": "ask"},
        {"id": "m2", "label": "answer", "arrow": "reply"},
    ],
}
_SEQ_CONNECTIONS = (
    {"id": "f1", "conn_type": "seq-from", "source": "m1", "target": "u"},
    {"id": "t1", "conn_type": "seq-to", "source": "m1", "target": "s"},
    {"id": "f2", "conn_type": "seq-from", "source": "m2", "target": "s"},
    {"id": "t2", "conn_type": "seq-to", "source": "m2", "target": "u"},
)


class TestASequenceDiagram:
    def test_lists_exactly_the_messages_and_participants_it_draws(self, tmp_path: Path) -> None:
        legend = get_diagram_type("sequence").reading_legend(_drawn(tmp_path, entities=_SEQUENCE))
        # An unstated sort is the default one, drawn and named as such.
        assert _meanings(legend) == {"message": {"Sync", "Reply"}, "participant": {"Actor", "Database"}}

    @pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
    def test_its_legend_is_drawn(self, tmp_path: Path) -> None:
        module = get_diagram_type("sequence")
        body = module.renderer.render_body(
            "Ask", [], [], "sequence", tmp_path, diagram_entities=_SEQUENCE,
            diagram_connections=[dict(c) for c in _SEQ_CONNECTIONS],
        )
        legend = module.reading_legend(_drawn(tmp_path, body, entities=_SEQUENCE))
        svg = _rendered(body_with_legend(body, legend, lens=_LEGEND), tmp_path, "sequence")
        assert "stick figure" in svg and "Reply" in svg


# ── activity ─────────────────────────────────────────────────────────────────

_ACTIVITY = {
    "action": [{"id": "a1", "label": "Check"}, {"id": "a2", "label": "Ship"}],
    "decision": [{"id": "d1", "condition": "in stock?", "then_label": "yes", "else_label": "no"}],
    "end": [{"id": "e1", "end_kind": "detach"}],
}
_ACT_CONNECTIONS = (
    {"id": "f1", "conn_type": "step-flow", "source": "a1", "target": "d1"},
    {"id": "f2", "conn_type": "step-then", "source": "d1", "target": "a2"},
    {"id": "f3", "conn_type": "step-else", "source": "d1", "target": "e1"},
)


class TestAnActivityDiagram:
    def _body(self, tmp_path: Path) -> str:
        return get_diagram_type("activity").renderer.render_body(
            "Orders", [], [], "activity", tmp_path, diagram_entities=_ACTIVITY,
            diagram_connections=[dict(c) for c in _ACT_CONNECTIONS],
        )

    def test_lists_exactly_the_nodes_and_ends_it_draws(self, tmp_path: Path) -> None:
        body = self._body(tmp_path)
        legend = get_diagram_type("activity").reading_legend(_drawn(tmp_path, body, entities=_ACTIVITY))
        meanings = _meanings(legend)
        assert meanings["node"] == {"Action", "Decision"}
        assert {"Start", "Detach"} <= meanings["flow"]
        assert ("Stop" in meanings["flow"]) == any(line.strip() == "stop" for line in body.splitlines())

    @pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
    def test_its_legend_is_drawn(self, tmp_path: Path) -> None:
        body = self._body(tmp_path)
        legend = get_diagram_type("activity").reading_legend(_drawn(tmp_path, body, entities=_ACTIVITY))
        svg = _rendered(body_with_legend(body, legend, lens=_LEGEND), tmp_path, "activity")
        assert "Decision" in svg and "Detach" in svg


# ── C4 ───────────────────────────────────────────────────────────────────────

_C4_BODY = """\
@startuml shop
!include <C4/C4_Container>
title Shop
Person(P_u, "User")
Container(C_s, "Store", "Python")
Rel(P_u, C_s, "buys")
@enduml
"""


class TestAC4View:
    def test_hands_the_legend_to_c4_plantuml_keeping_stereotypes_shown(self, tmp_path: Path) -> None:
        legend = get_diagram_type("c4-container").reading_legend(_drawn(tmp_path, _C4_BODY))
        assert legend.rows == ()
        assert legend.own_block.startswith('SHOW_LEGEND($hideStereotype="false")')

    def test_a_view_drawing_no_element_explains_nothing(self, tmp_path: Path) -> None:
        empty = "@startuml\n!include <C4/C4_Container>\ntitle Empty\n@enduml\n"
        assert get_diagram_type("c4-container").reading_legend(_drawn(tmp_path, empty)) == NO_LEGEND

    def test_the_readers_rows_do_not_add_a_second_legend(self, tmp_path: Path) -> None:
        lens = ReadingLens(legend=True, colour_by="risk")
        legend = get_diagram_type("c4-container").reading_legend(_drawn(tmp_path, _C4_BODY, lens=lens))
        shown = body_with_legend(_C4_BODY, legend, lens=lens)
        assert shown.count("SHOW_LEGEND") == 1
        assert "endlegend" not in shown

    @pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
    def test_its_legend_lists_the_kinds_drawn_and_the_stereotypes_stay(self, tmp_path: Path) -> None:
        legend = get_diagram_type("c4-container").reading_legend(_drawn(tmp_path, _C4_BODY))
        svg = _rendered(body_with_legend(_C4_BODY, legend, lens=_LEGEND), tmp_path, "c4-container")
        assert "Legend" in svg and "external system" not in svg
        assert "«container»" in svg or "&#171;container&#187;" in svg


# ── the control, and ArchiMate ───────────────────────────────────────────────


class TestTheControlIsOfferedWhereATypeAnswers:
    @pytest.mark.parametrize(("diagram_type", "body", "entities"), [
        ("datatype", "@startuml\n@enduml\n", _CLASSIFIERS),
        ("sequence", "@startuml\n@enduml\n", _SEQUENCE),
        ("activity", "@startuml\nstart\nstop\n@enduml\n", _ACTIVITY),
        ("c4-container", _C4_BODY, {}),
        ("c4-component", _C4_BODY, {}),
    ])
    def test_asked_through_the_catalogue(
        self, tmp_path: Path, diagram_type: str, body: str, entities: Mapping[str, object]
    ) -> None:
        drawn = _drawn(tmp_path, body, entities=entities)
        assert legend_of(diagram_type, drawn, runtime_catalogs()).explains_anything

    def test_a_type_that_explains_nothing_is_offered_nothing(self, tmp_path: Path) -> None:
        assert legend_of("gsn", _drawn(tmp_path), runtime_catalogs()) == NO_LEGEND
        assert legend_of("no-such-type", _drawn(tmp_path), runtime_catalogs()) == NO_LEGEND


class TestArchimateIsUnchanged:
    _BODY = '@startuml\nrectangle "Plan" <<capability>> as plan\nrectangle "Build" <<capability>> as build\n' \
        "plan --> build\n@enduml\n"

    @pytest.mark.parametrize("lens", [
        _LEGEND,
        ReadingLens(legend=True, colour_by="risk", element_kind_colouring=ElementKindColouring.MUTED),
    ])
    def test_the_routed_legend_is_the_composition_its_row_tests_pin(self, tmp_path: Path, lens: ReadingLens) -> None:
        repo = tmp_path / "repo"
        (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
        generate_static_includes(repo)
        placed = (("archimate-serving", "plan", "build"),)
        drawn = _drawn(repo, self._BODY, placed=placed, lens=lens)
        routed = body_with_legend(self._BODY, get_diagram_type("archimate-layered").reading_legend(drawn), lens=lens)
        notation = notation_in_use(
            self._BODY, placed, repo_root=repo, relation_notations=drawn.relation_notations
        )
        assert routed == body_with_reading_legend(
            self._BODY, lens=lens, declarations=ArchimateDeclarations.from_repo(repo),
            declared_labels=drawn.type_labels, connection_notations=notation.connection_notations,
            nested_types=notation.nested_types,
        )
        assert archimate_reading_legend(drawn).explains_anything
