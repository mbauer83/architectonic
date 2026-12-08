"""The layout first written down for a diagram: the renderer's arrangement, as it was drawn.

A diagram takes a layout over from the picture the renderer drew of it, and keeps that picture's lines
(owner, 2026-11-25): a line nothing moved touches stays as it was drawn (`routing.kept`), so no room has
to be made for the router before anything moves. Afterwards nothing moves that the layout's author did
not move, and a channel too narrow for the lines routed along it is the verifier's to report (W384).

Every element is placed at its corner, in whole pixels — an element holding its parts too, whose parts
have no place of their own to fit it round — and nothing is sized (owner, 2026-11-29): a size is stated
only where someone sized a shape deliberately. No grouping box is stated either, a grouping or a computed
box: one the layout does not state is fitted round its members wherever they are, and writing down where
PlantUML happened to draw one would freeze it there once its members moved. Relations are not stated.
"""

from __future__ import annotations

from dataclasses import replace

from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import Layout, Placed
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.layout.routing.scene import RoutingScene
from src.infrastructure.rendering.layout.arrangement import routing_input


def _written(diagram: LaidOutDiagram, scene: RoutingScene) -> Layout:
    """*scene*'s elements as a takeover writes them — those holding their parts, drawn as boxes, too — each
    at its corner, in whole pixels, by the identity the diagram uses; no grouping box and no size."""
    instance_of = diagram.instance_by_alias
    shapes = scene.elements if diagram.projected else {**scene.elements, **scene.boxes}
    return Layout(elements={
        instance_of[alias]: Placed(round(extent.left), round(extent.top))
        for alias, extent in shapes.items() if alias in instance_of
    })


def first_layout(picture: RenderedPicture, diagram: LaidOutDiagram) -> Layout:
    """The layout that writes *picture*'s arrangement down for *diagram*, as drawn.

    Whatever *diagram* states already is not consulted: this is the layout a diagram starts from.
    """
    return _written(diagram, routing_input(picture, replace(diagram, layout=Layout())).scene)
