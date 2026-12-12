"""Which boxes an ArchiMate body computes: the diagram's two box switches, read once.

A diagram states per kind of box whether the renderer computes it (`automatic`) or whether the boxes of that
kind are the diagram's own groupings (`own`). Layer boxes are computed unless the diagram says otherwise; type
boxes are not, unless it says so:

* **layer boxes** — one box per layer of what is drawn. Own, no layer box is computed: what no grouping
  holds stands on the canvas, outside any box.
* **type boxes** — a box round two or more elements of one type on a component canvas. Own, no canvas
  computes one, inside a box or out of it.

The switches decide; whether the diagram states a ruled grouping does not. A ruled grouping is one own
box among others, and claims its members before any box is computed over the rest.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.diagram_types.archimate._rendering_options import AUTOMATIC, LAYER_BOXES, TYPE_BOXES
from src.infrastructure.rendering._type_boxing import TypeBoxing, boxed_when_several, never_boxed


@dataclass(frozen=True)
class AutomaticBoxes:
    """The kinds of box a body computes, as the diagram's resolved rendering options state them."""

    layers: bool
    types: bool

    @classmethod
    def chosen(cls, options: Mapping[str, str]) -> AutomaticBoxes:
        return cls(layers=options.get(LAYER_BOXES) == AUTOMATIC, types=options.get(TYPE_BOXES) == AUTOMATIC)

    @property
    def type_boxing(self) -> TypeBoxing:
        """How every component canvas of the body decides whether a type gets a box."""
        return boxed_when_several if self.types else never_boxed

    def one_canvas(self, *, single_layer: bool, states_a_layer_box: bool) -> bool:
        """Whether what no grouping holds is drawn as one layer's canvas rather than in boxes or loose.

        A one-layer diagram has always been drawn as its layer's canvas. One whose layer boxes are its own
        is drawn so as well while it states no box ruled by layer, so that unchecking a switch changes
        nothing on a picture that had no layer box to write down — its type boxes written down or not.
        """
        return single_layer and (self.layers or not states_a_layer_box)
