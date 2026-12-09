"""What a write that changes a diagram's box switches does to its groupings — one function for every surface.

Unchecking a box switch makes the boxes of that kind drawn now the diagram's own (`box_write_down`): the picture
does not change, and nothing is asked. Re-checking one gives the diagram's own boxes of that kind back to the
renderer (`own_boxes.without_own_boxes`); boxes an author drew are of neither kind and stay.

"Drawn now" is the picture of what the write states — its members and its groupings — drawn with the switches as
they were. A write that already states the boxes written down (an editor that previewed the uncheck) draws no
computed box of that kind over them, so writing down again adds nothing: the function is its own fixed point.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from src.domain.diagrams.authored_groupings import RuleKind
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.own_boxes import NamedBox, without_own_boxes
from src.domain.diagrams.rendering_options import RenderingOption, computed_box_kinds
from src.infrastructure.rendering.layout.box_write_down import boxes_written_down

type Groupings = list[dict[str, object]]
#: The picture a composition draws with *groupings* and the rendering options given, joined to the diagram.
type PictureOf = Callable[[Groupings, Mapping[str, str]], tuple[RenderedPicture, LaidOutDiagram]]


@dataclass(frozen=True)
class BoxSwitching:
    """The groupings a write stores once its box switches are applied, and what changed, as its answer says it."""

    groupings: Groupings
    written_down: tuple[NamedBox, ...] = ()
    replaced: tuple[NamedBox, ...] = ()
    #: The entry of `groupings` each box written down became, by the rule key that addressed it while it was
    #: computed: how a caller that named an automatic box finds the own box it now is.
    written_by_rule_key: Mapping[str, dict[str, object]] = field(default_factory=dict)

    def answer(self) -> dict[str, list[dict[str, object]]]:
        return {
            "boxes_written_down": [box.to_mapping() for box in self.written_down],
            "boxes_replaced": [box.to_mapping() for box in self.replaced],
        }


def switched_boxes(
    declared: Sequence[RenderingOption], before: Mapping[str, str], after: Mapping[str, str],
    groupings: Sequence[dict[str, object]], picture_of: PictureOf,
) -> BoxSwitching:
    """*groupings* as a write switching *before*'s options to *after*'s stores them.

    *picture_of* is asked only where a switch is turned off, and then once.
    """
    computed_before, computed_after = computed_box_kinds(declared, before), computed_box_kinds(declared, after)
    turned_on: frozenset[RuleKind] = computed_after - computed_before
    turned_off: frozenset[RuleKind] = computed_before - computed_after
    kept, replaced = without_own_boxes(groupings, turned_on)
    if not turned_off:
        return BoxSwitching(kept, replaced=replaced)
    # Drawn as the diagram is now for the kinds turned off; a kind turned on is already given back.
    drawn_with = {**after, **{option.name: before.get(option.name, option.default) for option in _governing(
        declared, turned_off)}}
    picture, diagram = picture_of(kept, drawn_with)
    written = boxes_written_down(picture, diagram, kept, turned_off)
    return BoxSwitching(
        written.groupings, written_down=written.named, replaced=replaced, written_by_rule_key=written.by_rule_key,
    )


def _governing(declared: Sequence[RenderingOption], kinds: frozenset[RuleKind]) -> list[RenderingOption]:
    return [option for option in declared if option.switch is not None and option.switch.computes in kinds]
