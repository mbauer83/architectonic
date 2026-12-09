"""The component canvas as a diagram that states its boxes uses it: once per ruled box, once for the rest.

Each ruled box lays its own members out with the canvas a domain box uses; where the diagram's layer
boxes are its own, whatever no grouping holds stands on the canvas unboxed. Inside either, a type is
boxed where the diagram's type boxes are computed (`_automatic_boxes`), and where one of the diagram's own
type boxes holds exactly what the canvas lays out together (`_type_boxing`).

Each canvas ranks its components from zero. Their ranks are kept apart here, in the order the
canvases are laid out, so an arrow between two boxes is hinted along the order the diagram states
them in rather than by two unrelated counts that happen to differ.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.rendering._type_boxing import (
    CanvasLaidOut,
    OwnTypeBox,
    TypeBoxing,
    laid_out_round_own_type_boxes,
)


def layer_namespace(layer: str) -> str:
    """What keeps the aliases one layer's canvas mints apart from another's."""
    return f"{re.sub(r'[^A-Za-z0-9_]', '_', layer)}_"


@dataclass
class StatedBoxCanvases:
    """Lays out members through *canvas*, the diagram's component canvas with its shared inputs applied."""

    canvas: Callable[..., list[str]]
    #: The diagram's one rank map, which the connection lines read.
    group_index_by_alias: dict[str, int]
    #: Whether a type is boxed inside a stated box: only where the diagram's type boxes are computed.
    type_boxing: TypeBoxing
    #: Where each drawing stands in the order the diagram draws its members, by alias.
    drawing_order: Mapping[str, int]
    _ranks_given: int = 0

    def in_box(
        self, members: Sequence[EntityRecord], stereotype: str, indent: str, alias_namespace: str,
        own_type_boxes: Sequence[OwnTypeBox] = (),
    ) -> CanvasLaidOut:
        """*members* laid out inside a ruled box, with those of *own_type_boxes* the canvas draws in place."""
        laid_out = laid_out_round_own_type_boxes(
            functools.partial(
                self.canvas, grouping=stereotype, indent=indent, alias_namespace=alias_namespace,
                type_boxing=self.type_boxing,
            ),
            members, own_type_boxes, self.drawing_order,
        )
        for alias, rank in laid_out.ranks.items():
            self.group_index_by_alias[alias] = self._ranks_given + rank
        self._ranks_given += max(laid_out.ranks.values(), default=-1) + 1
        return laid_out

    def unboxed(self, layer: str, stereotype: str, members: Sequence[EntityRecord],
                own_type_boxes: Sequence[OwnTypeBox] = ()) -> CanvasLaidOut:
        """What no grouping holds of one *layer*, standing directly on the canvas: the layer's own canvas, as
        it is drawn inside a layer box."""
        return self.in_box(members, stereotype, "", layer_namespace(layer), own_type_boxes)
