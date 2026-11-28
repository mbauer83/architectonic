"""The shapes a layout carries with another: a note drawn against one shape, and moved where it moves.

A picture may draw a shape the diagram states nothing about — PlantUML's note against a class, holding its
key or its generalization set — which no layout can address. Left where the renderer drew it, it would stay
behind when the shape it describes is moved, and point at nothing. So a shape the diagram does not address,
and that the layout does not place, is carried by the one shape it belongs to: the one shape a relation
joins it to, or else the one it is drawn against (its pointer touches that shape's border). It moves as
that shape's corner moves. A shape belonging to none, or to several, stays where it was drawn.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.rendered_picture import RenderedPicture

#: How near a shape's border another shape's outline has to come to be drawn against it.
_TOUCHING = 1.0


def _touches(one: Extent, other: Extent) -> bool:
    return (
        one.left <= other.right + _TOUCHING and other.left <= one.right + _TOUCHING
        and one.top <= other.bottom + _TOUCHING and other.top <= one.bottom + _TOUCHING
    )


def _owner(alias: str, picture: RenderedPicture, addressed: Mapping[str, str]) -> str | None:
    joined = {
        other for relation in picture.relations if alias in relation.ends
        for other in relation.ends if other != alias
    }
    if joined:
        return next(iter(joined)) if len(joined) == 1 and next(iter(joined)) in addressed else None
    extent = picture.elements[alias].extent
    touching = [
        other for other, drawn in picture.elements.items()
        if other != alias and other in addressed and _touches(extent, drawn.extent)
    ]
    return touching[0] if len(touching) == 1 else None


def carried_along(
    picture: RenderedPicture, diagram: LaidOutDiagram, placed: Mapping[str, Extent]
) -> dict[str, Extent]:
    """Where each unaddressed, unplaced shape of *picture* goes with the shape it belongs to, now at *placed*."""
    addressed = diagram.instance_by_alias
    carried: dict[str, Extent] = {}
    for alias, drawn in picture.elements.items():
        if alias in addressed:
            continue
        owner = _owner(alias, picture, addressed)
        if owner is None or owner not in placed:
            continue
        was, now = picture.elements[owner].extent, placed[owner]
        dx, dy = now.left - was.left, now.top - was.top
        if dx or dy:
            extent = drawn.extent
            carried[alias] = Extent(extent.left + dx, extent.top + dy, extent.right + dx, extent.bottom + dy)
    return carried
