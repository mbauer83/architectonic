"""Whether what PlantUML drew is its error picture rather than the diagram, and what it is drawn as instead.

PlantUML exits 0 when GraphViz cannot lay a diagram out and draws the failure into the picture instead.
A stack trace on stderr is one signal; an `EmptySvgException` out of dot's orthogonal router prints
nothing and is stated only in the picture, where SVG carries it as text. So a crash can be recognised
in an SVG from either signal, and in a PNG only from stderr: every render reads its verdict in SVG.

GraphViz crashes shape-dependently, and older releases on shapes current ones lay out: 2.42 and 2.43
crash on one cluster of a hundred unconnected leaves under `linetype ortho`, and on a viewpoint diagram
whose hidden ordering links meet a one-member box, both of which 14.1 draws. So a crash is not the end
of a picture. The body is drawn again giving up, in turn, what GraphViz failed on (`RECOVERIES`), and the
first that draws is served with a warning saying what was given up. Only where none draws is there no
picture: the write path then keeps the previous one, and an on-demand render answers `LAYOUT_FAILURE`.
"""

from __future__ import annotations

from collections.abc import Callable

from src.application.plantuml_drawing import PictureFormat
from src.application.puml_relation_parsing import without_layout_links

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


#: What a body is told last, overriding whatever line routing came before: lines drawn unrouted.
_UNROUTED = "skinparam linetype polyline\n"


def without_ortho(prepared: str) -> str:
    """*prepared*, PlantUML told last to draw its lines unrouted rather than at right angles.

    Said last so it overrides both the body and the includes preparation expands into it. A diagram that
    states a layout loses nothing it states: its layout routes the lines it states, and a line nothing
    moved keeps the course PlantUML drew (`routing.kept`).
    """
    end = prepared.rfind("@enduml")
    return prepared + _UNROUTED if end < 0 else prepared[:end] + _UNROUTED + prepared[end:]


def without_ortho_or_layout_links(prepared: str) -> str:
    """*prepared* without its hidden ordering links, and its lines drawn unrouted."""
    return without_ortho(without_layout_links(prepared))


#: Said of a picture GraphViz could draw only with its lines unrouted.
DRAWN_WITHOUT_RIGHT_ANGLES = (
    "GraphViz, the layout engine, failed to draw this diagram's lines at right angles, so they are drawn "
    "without them"
)

#: Said of a picture GraphViz could draw only without the body's hidden ordering links.
DRAWN_WITHOUT_LAYOUT_LINKS = (
    "GraphViz, the layout engine, failed to lay this diagram out with its hidden ordering links, so it is "
    "drawn without them and its boxes may stand in another order"
)

#: Said of a picture GraphViz could draw only without either.
DRAWN_WITHOUT_EITHER = (
    "GraphViz, the layout engine, failed to lay this diagram out, so it is drawn without its hidden ordering "
    "links and its lines are not drawn at right angles"
)

#: What a body GraphViz crashed on is drawn as instead, in order, and what each tells its reader. Right
#: angles are given up first, because they are what a reader misses least; the ordering links next,
#: keeping right angles; and both last.
RECOVERIES: tuple[tuple[Callable[[str], str], str], ...] = (
    (without_ortho, DRAWN_WITHOUT_RIGHT_ANGLES),
    (without_layout_links, DRAWN_WITHOUT_LAYOUT_LINKS),
    (without_ortho_or_layout_links, DRAWN_WITHOUT_EITHER),
)

#: The warnings a recovery gives, by which a caller that stores a source can tell which it was drawn from.
GAVE_UP_LAYOUT_LINKS: frozenset[str] = frozenset({DRAWN_WITHOUT_LAYOUT_LINKS, DRAWN_WITHOUT_EITHER})
