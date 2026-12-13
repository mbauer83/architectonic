"""Where GraphViz crashes laying a diagram out, every render still answers a picture, and says what it gave up.

GraphViz crashes shape-dependently, and its older releases on shapes current ones lay out. Two bodies
here crash GraphViz 2.42 and 2.43 and are drawn by 14.1: one cluster of a hundred unconnected leaves
under `linetype ortho`, and a viewpoint diagram whose hidden ordering links meet a one-member box,
which crashes with or without ortho. PlantUML then drew its stack trace as the picture, and every
render but a laid-out one answered no picture at all. Now each is drawn from the first recovery
GraphViz can lay out (`drawn_crash.RECOVERIES`), with a warning, through the real renderer.

Whether GraphViz crashes on a body is a fact about the GraphViz installed, so the real-renderer tests
hold what is true on any: a picture always, and the warning exactly where the body itself crashes. The
recovery order and every path's use of it are held on any machine by a PlantUML that crashes on chosen
sources.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.plantuml_drawing import Drawn, PictureFormat
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS
from src.infrastructure.rendering import plantuml_runner
from src.infrastructure.rendering.drawn_crash import (
    DRAWN_WITHOUT_EITHER,
    DRAWN_WITHOUT_LAYOUT_LINKS,
    DRAWN_WITHOUT_RIGHT_ANGLES,
    ERROR_IMAGE_MARKERS,
    LAYOUT_FAILURE,
    RECOVERIES,
    drew_a_crash,
)
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rendering.layout.diagram_picture import measure_composition
from src.infrastructure.rendering.puml_runtime import (
    _prepare_body,
    render_puml_bytes,
    render_puml_preview,
    render_puml_svg,
)
from tests.support.rendered_pictures import plantuml_available

_CRASHES = Path(__file__).parents[1] / "fixtures" / "plantuml_crashes"

#: Each body, and the diagram type it is prepared as.
_BODIES = {
    "one-cluster-of-unconnected-leaves-under-ortho.puml": None,
    "ordering-links-meeting-a-one-member-box.puml": "archimate-layered",
}

needs_plantuml = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_RECOVERY_WARNINGS = {said for _recover, said in RECOVERIES}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / DIAGRAM_CATALOG / DIAGRAMS).mkdir(parents=True)
    generate_static_includes(root)
    return root


def _crashes_here(body: str, repo: Path, diagram_type: str | None) -> bool:
    drawn = plantuml_runner.PLANTUML.draw(_prepare_body(body, repo, diagram_type), "svg")
    assert isinstance(drawn, Drawn) and drawn.picture is not None
    return drew_a_crash(drawn.picture, drawn.diagnostics, "svg")


@needs_plantuml
@pytest.mark.parametrize(("name", "diagram_type"), _BODIES.items())
def test_a_body_graphviz_crashes_on_is_drawn_and_says_so(name: str, diagram_type: str | None, repo: Path) -> None:
    body = (_CRASHES / name).read_text(encoding="utf-8")
    crashes = _crashes_here(body, repo, diagram_type)

    svg, warnings = render_puml_svg(body, repo, diagram_type)

    assert svg is not None and not drew_a_crash(svg.encode(), "", "svg")
    assert "<svg" in svg
    assert LAYOUT_FAILURE not in warnings
    assert bool(_RECOVERY_WARNINGS.intersection(warnings)) is crashes, warnings


@needs_plantuml
@pytest.mark.parametrize(("name", "diagram_type"), _BODIES.items())
def test_a_body_graphviz_crashes_on_is_drawn_as_png_too(name: str, diagram_type: str | None, repo: Path) -> None:
    body = (_CRASHES / name).read_text(encoding="utf-8")
    crashes = _crashes_here(body, repo, diagram_type)

    png, media_type, warnings = render_puml_bytes(body, repo, "png", diagram_type)

    assert png is not None and png.startswith(b"\x89PNG") and media_type == "image/png"
    assert bool(_RECOVERY_WARNINGS.intersection(warnings)) is crashes, warnings


@needs_plantuml
def test_where_this_graphviz_crashes_on_a_body_it_recovers(repo: Path) -> None:
    """The case the fallback exists for, shown where it happens: 2.42 and 2.43 crash on both bodies."""
    crashing = [
        (name, kind) for name, kind in _BODIES.items()
        if _crashes_here((_CRASHES / name).read_text(encoding="utf-8"), repo, kind)
    ]
    if not crashing:
        pytest.skip("the GraphViz installed lays both bodies out; the crashes are specific to older ones")
    for name, kind in crashing:
        svg, warnings = render_puml_svg((_CRASHES / name).read_text(encoding="utf-8"), repo, kind)
        assert svg is not None, (name, warnings)
        assert _RECOVERY_WARNINGS.intersection(warnings), (name, warnings)


class _CrashingOn:
    """A PlantUML that crashes on any source *crashes* says it does, drawing every other one; counting draws."""

    def __init__(self, crashes) -> None:  # noqa: ANN001 - a predicate over a source
        self._crashes = crashes
        self.draws = 0

    def draw(self, source: str, fmt: PictureFormat, *, timeout: float = 60.0) -> Drawn:
        del timeout
        self.draws += 1
        if self._crashes(source):
            return Drawn((f"<svg><text>{ERROR_IMAGE_MARKERS[0]}</text></svg>".encode(),))
        if fmt == "png":
            return Drawn((b"\x89PNG-drawn",))
        return Drawn((b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect/></svg>',))


_ORDERED = '@startuml\nrectangle "A" as A\nrectangle "B" as B\nA -[hidden]right- B\n@enduml\n'

_ROUTED = "linetype polyline"
_LINKED = "-[hidden]"


@pytest.mark.parametrize(
    ("crashes", "said"),
    [
        (lambda source: _ROUTED not in source, DRAWN_WITHOUT_RIGHT_ANGLES),
        (lambda source: _LINKED in source, DRAWN_WITHOUT_LAYOUT_LINKS),
        (lambda source: _LINKED in source or _ROUTED not in source, DRAWN_WITHOUT_EITHER),
    ],
    ids=["ortho", "ordering links", "both"],
)
def test_each_recovery_is_tried_in_turn_and_said(
    crashes, said: str, repo: Path, monkeypatch: pytest.MonkeyPatch,  # noqa: ANN001
) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _CrashingOn(crashes))

    svg, warnings = render_puml_svg(_ORDERED, repo, None)

    assert svg is not None and warnings == [said]


def test_a_body_nothing_recovers_is_still_no_picture_and_the_failure(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _CrashingOn(lambda _source: True))

    svg, warnings = render_puml_svg(_ORDERED, repo, None)

    assert svg is None and warnings == [LAYOUT_FAILURE]


def test_a_preview_and_a_png_recover_as_every_render_does(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _CrashingOn(lambda source: _ROUTED not in source))

    image, said = render_puml_preview(_ORDERED, repo)
    png, media_type, told = render_puml_bytes(_ORDERED, repo, "png", None)

    assert image is not None and image.startswith("data:image/svg+xml;base64,") and said == [DRAWN_WITHOUT_RIGHT_ANGLES]
    assert png == b"\x89PNG-drawn" and media_type == "image/png" and told == [DRAWN_WITHOUT_RIGHT_ANGLES]


def test_a_crash_is_remembered_so_the_next_request_draws_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A preview of a crashing body took about five seconds a request, drawn and crashing every time."""
    plantuml = _CrashingOn(lambda source: _LINKED in source)
    monkeypatch.setattr(plantuml_runner, "PLANTUML", plantuml)

    first, _said = render_puml_svg(_ORDERED, repo, None)
    drawn_first = plantuml.draws
    again, said = render_puml_svg(_ORDERED, repo, None)

    assert first == again and said == [DRAWN_WITHOUT_LAYOUT_LINKS]
    assert drawn_first >= 2 and plantuml.draws == drawn_first


def test_a_composition_drawn_without_its_ordering_links_is_stored_without_them(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _CrashingOn(lambda source: _LINKED in source))
    monkeypatch.setattr(
        "src.application.verification.artifact_verifier_syntax.find_plantuml_jar", lambda: repo / "plantuml.jar",
    )

    source, svg = measure_composition(_ORDERED, repo, "archimate-motivation")

    assert _LINKED not in source and 'rectangle "B" as B' in source
    assert "<svg" in svg


def test_a_composition_drawn_as_it_stands_is_stored_as_it_stands(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _CrashingOn(lambda source: _ROUTED not in source))
    monkeypatch.setattr(
        "src.application.verification.artifact_verifier_syntax.find_plantuml_jar", lambda: repo / "plantuml.jar",
    )

    source, _svg = measure_composition(_ORDERED, repo, "archimate-motivation")

    assert source == _ORDERED
