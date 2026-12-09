"""Whether a canvas draws a box round the elements of one type it lays out together, and which box.

A component canvas lays its members out in batches of one type. Two things decide whether a batch is boxed:

* the **automatic rule** (`boxed_when_several`), where the diagram's type boxes are computed; where they are
  the diagram's own, no canvas computes one (`never_boxed`);
* the diagram's **own type boxes** (`OwnTypeBoxes`). One whose members are exactly a batch is drawn by the
  canvas, where the canvas places that type — as the computed box it was written down from was drawn, so that
  writing a box down moves nothing. One whose members are no single batch of the canvas (an element of its
  type joined a flow since, say) cannot be drawn there, and is left to whoever draws the diagram's groupings.

Which of a canvas's own type boxes stand as a batch is only known by laying the canvas out, so
`laid_out_round_own_type_boxes` asks it: with every box first, then with those it drew, until it draws all it
is given. The members of a box it does not draw are not its to lay out.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field

from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import EntityRecord

#: Decides whether the elements of one type get a computed box: how many there are, and whether the caller
#: asked for single ones to be boxed too.
TypeBoxing = Callable[[int, bool], bool]


def boxed_when_several(count: int, box_singletons: bool) -> bool:
    """The automatic rule: a type is boxed when it has several elements, or the caller insists."""
    return count > 1 or box_singletons


def never_boxed(count: int, box_singletons: bool) -> bool:
    """For a diagram whose type boxes are its own: nothing is boxed that no grouping says is."""
    del count, box_singletons
    return False


@dataclass(frozen=True)
class OwnTypeBox:
    """One of the diagram's own type boxes, as a canvas draws it: under the grouping's label, look and alias."""

    label: str
    stereotype: str
    alias: str
    records: tuple[EntityRecord, ...]

    @property
    def members(self) -> frozenset[str]:
        return frozenset(alias for record in self.records if (alias := normalize_puml_alias(record.display_alias)))


@dataclass
class OwnTypeBoxes:
    """The own type boxes one canvas is given to draw, and which of them it has drawn."""

    boxes: tuple[OwnTypeBox, ...] = ()
    drawn: list[OwnTypeBox] = field(default_factory=list)

    def round(self, batch: Sequence[str]) -> OwnTypeBox | None:
        """The box whose members are exactly *batch*, taken as drawn; None where there is none."""
        members = frozenset(batch)
        found = next((box for box in self.boxes if box.members == members and box not in self.drawn), None)
        if found is not None:
            self.drawn.append(found)
        return found

    def gathers(self, alias: str, others: Collection[str]) -> bool:
        """Whether a box holds *alias* together with one of *others*: what draws an element no relation ties
        to its type's layer inside that layer's box."""
        return any(alias in box.members and not box.members.isdisjoint(others) for box in self.boxes)


@dataclass(frozen=True)
class CanvasLaidOut:
    """One canvas laid out: its lines, the rank it gave each member, and the own type boxes it drew."""

    lines: list[str]
    ranks: dict[str, int]
    drawn: tuple[OwnTypeBox, ...] = ()

    @property
    def records(self) -> list[EntityRecord]:
        """The members the drawn boxes brought to the canvas."""
        return [record for box in self.drawn for record in box.records]


def laid_out_round_own_type_boxes(
    canvas: Callable[..., list[str]], held: Sequence[EntityRecord], boxes: Sequence[OwnTypeBox],
    drawing_order: Mapping[str, int],
) -> CanvasLaidOut:
    """*canvas* over *held* and the members of as many of *boxes* as it draws as a batch each.

    *canvas* is a component canvas with everything but its members, its rank map and its own type boxes
    applied. Members are given to it in *drawing_order*, by alias, which is the order it reads a flow in.
    """
    wanted = tuple(boxes)
    while True:
        given = OwnTypeBoxes(wanted)
        members = sorted(
            [*held, *(record for box in wanted for record in box.records)],
            key=lambda record: drawing_order.get(normalize_puml_alias(record.display_alias), len(drawing_order)),
        )
        ranks: dict[str, int] = {}
        lines = canvas(top_entities=members, group_index_by_alias=ranks, own_type_boxes=given)
        if len(given.drawn) == len(wanted):
            return CanvasLaidOut(lines, ranks, wanted)
        # Fewer each time round, so this ends: with none wanted, the canvas has none to draw.
        wanted = tuple(given.drawn)
