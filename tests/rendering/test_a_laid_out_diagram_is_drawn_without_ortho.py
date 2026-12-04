"""A diagram drawn for a layout is drawn without ortho where GraphViz cannot route it orthogonally.

GraphViz's orthogonal router crashed on nested clusters (shape-dependently: the same body without its
icons draws) and PlantUML drew its stack trace in place of the diagram, exiting 0. Every render answers
that picture as no picture and a warning. A picture a layout is drawn from is needed for where its boxes
are, and the layout routes its lines, so it is drawn again without ortho and says so; a diagram drawn as
PlantUML draws it is still refused. The fixture is a prepared body the layout routes generated and could
not measure.

Whether GraphViz crashes on it is a fact about the GraphViz installed: 2.43 does, 14.1 routes it. So the
crash itself is shown only where it happens, and the fallback is held on every machine by a draw that
answers PlantUML's error picture for a body still routed orthogonally, which is all the fallback reads.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.plantuml_drawing import Drawn, PictureFormat
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS
from src.infrastructure.rendering import plantuml_runner
from src.infrastructure.rendering.drawn_crash import ERROR_IMAGE_MARKERS, LAYOUT_FAILURE, drew_a_crash
from src.infrastructure.rendering.laid_out_rendering import DRAWN_WITHOUT_ORTHO, without_ortho
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

_CRASHING = Path(__file__).parents[1] / "fixtures" / "plantuml_crashes" / "nested-clusters-under-ortho.puml"

needs_plantuml = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


def _crashed(body: str) -> bool:
    drawn = plantuml_runner.PLANTUML.draw(body, "svg")
    assert isinstance(drawn, Drawn) and drawn.picture is not None
    return drew_a_crash(drawn.picture, drawn.diagnostics, "svg")


@pytest.fixture
def an_orthogonal_router_that_crashes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every body still routed orthogonally draws PlantUML's error picture, as it does where GraphViz crashes."""
    draw = plantuml_runner.PLANTUML.draw

    def crashing(body: str, fmt: PictureFormat, **named: object) -> object:
        if without_ortho("") in body:
            return draw(body, fmt, **named)  # type: ignore[arg-type]
        return Drawn((f"<svg><text>{ERROR_IMAGE_MARKERS[0]}</text></svg>".encode(),))

    monkeypatch.setattr(plantuml_runner.PLANTUML, "draw", crashing)


@needs_plantuml
def test_where_graphviz_crashes_on_the_fixture_under_ortho_it_draws_it_without() -> None:
    body = _CRASHING.read_text(encoding="utf-8")
    if not _crashed(body):
        pytest.skip("the GraphViz installed routes this body orthogonally; the crash is specific to others")
    assert not _crashed(without_ortho(body))


@needs_plantuml
@pytest.mark.usefixtures("an_orthogonal_router_that_crashes")
def test_a_picture_drawn_for_a_layout_falls_back_and_says_so_and_no_other_does(tmp_path: Path) -> None:
    (tmp_path / DIAGRAM_CATALOG / DIAGRAMS).mkdir(parents=True)
    body = _CRASHING.read_text(encoding="utf-8")

    svg, warnings = render_puml_svg(body, tmp_path, None, for_a_layout=True)
    assert svg is not None and not drew_a_crash(svg.encode(), "", "svg")
    assert DRAWN_WITHOUT_ORTHO in warnings

    plain, said = render_puml_svg(body, tmp_path, None)
    assert plain is None and said == [LAYOUT_FAILURE]


def test_the_unrouted_lines_are_said_last_so_they_override_the_body_and_the_includes() -> None:
    drawn = without_ortho("@startuml\nskinparam linetype ortho\nA -> B\n@enduml\n")
    assert drawn.index("skinparam linetype polyline") > drawn.index("skinparam linetype ortho")
    assert drawn.index("skinparam linetype polyline") > drawn.index("A -> B")
    assert drawn.rstrip().endswith("@enduml")
