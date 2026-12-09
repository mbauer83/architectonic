"""What no grouping of a diagram holds, drawn layer by layer: on one canvas, loose, or in computed layer boxes.

Three pictures, decided by the diagram's box switches (`_automatic_boxes`):

* **one canvas** — a diagram of one layer has always been drawn as that layer's canvas, with no box round it;
* **loose** — the layer boxes are the diagram's own, so none is computed: each layer's canvas stands as it is;
* **layer boxes** — one computed box per layer, stacked in layer order (`_domain_boxes`).

In each, a layer's canvas is offered the diagram's own type boxes standing directly in that layer and draws
those that hold what it lays out together (`_type_boxing`); one it cannot draw in place is drawn by the
grouping emitter beside what the canvas lays out — before a canvas standing at the top, inside a layer box
after its canvas.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.rendering._authored_grouping_rendering import GroupingsDrawn
from src.infrastructure.rendering._domain_boxes import LayerContent, render_domain_boxes
from src.infrastructure.rendering._stated_box_canvases import StatedBoxCanvases, layer_namespace
from src.infrastructure.rendering._type_boxing import laid_out_round_own_type_boxes


@dataclass(frozen=True)
class LayerCanvases:
    """The diagram's layers and what draws them: its component canvas, its groupings, and its rank maps."""

    ordered_layers: Sequence[str]
    #: What no grouping holds of each layer, in the order the diagram draws its members.
    held: Mapping[str, Sequence[EntityRecord]]
    groupings: GroupingsDrawn
    canvas: Callable[..., list[str]]
    stated_boxes: StatedBoxCanvases
    stereotype_of: Callable[[str], str]
    connection_alias_pairs: frozenset[frozenset[str]]
    #: The rank maps the connection lines read, filled here.
    group_index_by_alias: dict[str, int]
    domain_rank_by_alias: dict[str, int]

    def on_one_canvas(self) -> list[str]:
        layer = self.ordered_layers[0]
        laid_out = laid_out_round_own_type_boxes(
            functools.partial(self.canvas, grouping=self.stereotype_of(layer)),
            self.held[layer], self.groupings.own_type_boxes(layer), self.stated_boxes.drawing_order,
        )
        self.group_index_by_alias.update(laid_out.ranks)
        return [*self.groupings.left_by_canvas(layer, laid_out, indent=""), *laid_out.lines]

    def loose(self) -> list[str]:
        laid_out = {
            layer: self.stated_boxes.unboxed(layer, self.stereotype_of(layer), self.held[layer], offered)
            for layer in self.ordered_layers
            if (offered := self.groupings.own_type_boxes(layer)) or self.held[layer]
        }
        left = [
            line for layer, one in laid_out.items() for line in self.groupings.left_by_canvas(layer, one, indent="")
        ]
        return [*left, *(line for one in laid_out.values() for line in one.lines)]

    def in_layer_boxes(self) -> list[str]:
        layers: dict[str, LayerContent] = {}
        for layer in self.ordered_layers:
            laid_out = laid_out_round_own_type_boxes(
                functools.partial(
                    self.canvas, grouping=self.stereotype_of(layer), indent="  ",
                    alias_namespace=layer_namespace(layer),
                ),
                self.held[layer], self.groupings.own_type_boxes(layer), self.stated_boxes.drawing_order,
            )
            self.group_index_by_alias.update(laid_out.ranks)
            layers[layer] = LayerContent(
                [*self.held[layer], *laid_out.records],
                [*laid_out.lines, *self.groupings.left_by_canvas(layer, laid_out, indent="  ")],
            )
        return render_domain_boxes(
            self.ordered_layers, layers, stereotype_of=self.stereotype_of,
            connection_alias_pairs=self.connection_alias_pairs, domain_rank_by_alias=self.domain_rank_by_alias,
        )
