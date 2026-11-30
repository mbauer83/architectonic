"""Whether what PlantUML drew is its error picture rather than the diagram: the one reading of it.

PlantUML exits 0 when GraphViz cannot lay a diagram out and draws the failure into the picture instead.
A stack trace on stderr is one signal; an `EmptySvgException` out of dot's orthogonal router prints
nothing and is stated only in the picture, where SVG carries it as text. So a crash can be recognised
in an SVG from either signal, and in a PNG only from stderr. The write path reads it here to keep the
previous picture, and every on-demand render to answer no picture with a warning — the preview once
answered the crash picture with none, and the layout routes measured one. A picture drawn for a layout
is then drawn again without ortho (`laid_out_rendering.without_ortho`).
"""

from __future__ import annotations

from src.application.plantuml_drawing import PictureFormat

#: What a caller is told when PlantUML drew its error picture in place of the diagram.
LAYOUT_FAILURE = "PlantUML could not lay this diagram out (a layout failure) and drew an error picture instead"

#: Text PlantUML draws *into* the picture when it cannot lay a diagram out.
ERROR_IMAGE_MARKERS: tuple[str, ...] = ("An error has occurred", "has crashed")


def is_error_render(stderr: str) -> bool:
    """True when PlantUML's diagnostics say it drew an error image instead of a diagram."""
    return "Exception" in stderr


def is_error_picture(svg: str) -> bool:
    """True when a rendered SVG is PlantUML's error picture rather than the diagram."""
    return any(marker in svg for marker in ERROR_IMAGE_MARKERS)


def drew_a_crash(picture: bytes, diagnostics: str, fmt: PictureFormat) -> bool:
    """True when *picture*, drawn in *fmt* with *diagnostics* on stderr, is the error picture."""
    if is_error_render(diagnostics):
        return True
    return fmt == "svg" and is_error_picture(picture.decode("utf-8", errors="replace"))
