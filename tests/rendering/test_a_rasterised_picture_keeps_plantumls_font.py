"""A PNG rasterised from PlantUML's SVG draws its labels in the faces PlantUML measured them in.

PlantUML names only the generic family (`font-family="sans-serif"`) and spaces each run to the width
Java measured in fontconfig's face for it. resvg's own default for `sans-serif` is `Arial`, so where that
is not the host's face every label is drawn too wide or too narrow and a title loses its bold. The
rasteriser therefore hands resvg the family fontconfig names for each generic family, and drawing
`sans-serif` must be drawing that family — regular and bold alike.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from src.infrastructure.rendering import svg_to_png
from src.infrastructure.rendering.generic_font_families import host_generic_families
from src.infrastructure.rendering.laid_out_rendering import png_like_plantuml

pytestmark = pytest.mark.skipif(
    "sans_serif_family" not in host_generic_families(), reason="no fontconfig on this host to name a family"
)


def _label(family: str, weight: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="40" viewBox="0 0 240 40">'
        f'<text x="4" y="26" font-family="{family}" font-size="14" font-weight="{weight}" '
        'lengthAdjust="spacing" textLength="200">Architecture Conformance Review</text></svg>'
    )


def test_the_rasteriser_names_the_hosts_face_for_each_generic_family(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []

    def capture(*_args: object, **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        sent.append(json.loads(kwargs["input"]))
        return subprocess.CompletedProcess(args=[], returncode=0, stdout=b"png", stderr=b"")

    monkeypatch.setattr(svg_to_png.subprocess, "run", capture)
    svg_to_png.draw_svg_to_png(_label("sans-serif", "400"), width=240, height=40)

    assert sent[0]["families"] == host_generic_families()
    assert sent[0]["families"]["sans_serif_family"]


@pytest.mark.parametrize("weight", ["400", "700"])
def test_a_generic_label_is_drawn_in_the_family_plantuml_measured(weight: str) -> None:
    measured = host_generic_families()["sans_serif_family"]

    def drawn(family: str) -> bytes:
        return svg_to_png.draw_svg_to_png(_label(family, weight), width=240, height=40, background="#FFFFFF")

    assert drawn("sans-serif") == drawn(measured)


def test_a_bold_label_keeps_its_weight() -> None:
    def drawn(weight: str) -> bytes:
        return svg_to_png.draw_svg_to_png(_label("sans-serif", weight), width=240, height=40, background="#FFFFFF")

    assert drawn("700") != drawn("400")


def test_a_finished_picture_is_rasterised_in_the_same_face() -> None:
    measured = host_generic_families()["sans_serif_family"]

    assert png_like_plantuml(_label("sans-serif", "700")) == png_like_plantuml(_label(measured, "700"))
