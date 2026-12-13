"""A preview of a body PlantUML cannot lay out answers no picture and says why.

PlantUML exits 0 when GraphViz's orthogonal router fails and draws the failure into the picture,
printing nothing to stderr. The preview drew PNG, where that failure cannot be read, and answered the
stack-trace picture as the diagram with `warnings: []`. It now draws SVG and reads the picture through
the one reading of a crash (`drawn_crash`), as the write path does.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from src.application.plantuml_drawing import Drawn, PictureFormat
from src.infrastructure.rendering import plantuml_runner
from src.infrastructure.rendering.puml_runtime import render_puml_preview

_CRASH_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg">'
    b"<text>An error has occurred : java.lang.IllegalStateException</text></svg>"
)
_GOOD_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/></svg>'


class _Answering:
    def __init__(self, picture: bytes) -> None:
        self.asked: list[PictureFormat] = []
        self._drawn = Drawn((picture,), "")

    def draw(self, source: str, fmt: PictureFormat, *, timeout: float = 60.0) -> Drawn:
        del source, timeout
        self.asked.append(fmt)
        return self._drawn


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return tmp_path


def _body() -> str:
    # A body no other test draws, so no kept picture answers in PlantUML's place.
    return f"@startuml\nrectangle \"{uuid.uuid4().hex}\" as A\n@enduml\n"


def test_a_crash_drawn_with_nothing_on_stderr_that_nothing_recovers_is_no_picture_and_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plantuml = _Answering(_CRASH_SVG)
    monkeypatch.setattr(plantuml_runner, "PLANTUML", plantuml)

    image, warnings = render_puml_preview(_body(), _repo(tmp_path))

    assert image is None
    assert any("layout failure" in w for w in warnings)
    assert set(plantuml.asked) == {"svg"}


def test_a_picture_that_is_the_diagram_is_answered_as_svg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plantuml_runner, "PLANTUML", _Answering(_GOOD_SVG))

    image, warnings = render_puml_preview(_body(), _repo(tmp_path))

    assert image is not None and image.startswith("data:image/svg+xml;base64,")
    assert warnings == []
