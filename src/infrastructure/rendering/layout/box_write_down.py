"""The boxes a picture computes of a kind, written down as the diagram's own: what unchecking a box switch does.

Read off the picture PlantUML drew, as `box_identities` reads which box is which: a computed box is told by its
alias's kind and by what is drawn inside it, never by recomputing the renderer. Each box of a kind being turned
off becomes one grouping that draws the same box with the same members:

* a **layer box** becomes `{rule: {domain: …}}`, at the top, in the order the picture draws them;
* a **type box** becomes `{rule: {type: …}}` inside the grouping for the box round it — a layer box written down
  in the same step, or a grouping the diagram states — or at the top where nothing own is round it (a top-level
  type box is drawn inside its layer's computed box). Where the rule would take more than the box holds (a type
  boxed on one side of a flow and bare on the other, or boxed twice), the box is written down as a listed
  grouping marked with its kind instead.

Nothing is asked of the model: the picture says what each box holds. The grouping ids are the write's to mint.
"""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Iterator, Sequence
from typing import NamedTuple

from src.domain.diagrams.authored_groupings import GROUPING_BOX_KIND_KEY, GROUPING_ID_KEY, RuleKey, RuleKind
from src.domain.diagrams.layout.box_aliases import BoxKind
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.own_boxes import NamedBox
from src.domain.diagrams.recorded_references import GROUPING_MEMBERS_KEY, GROUPING_RULE_KEY, GROUPING_SUBGROUPS_KEY
from src.infrastructure.rendering.layout.box_identities import box_keys_by_alias, computed_boxes

type Entry = dict[str, object]


def _label(picture: RenderedPicture, alias: str) -> str:
    """The title a box is drawn with, without the stereotype PlantUML sets above it (`«BusinessGrouping»`)."""
    return " ".join(
        word.text for word in picture.boxes[alias].words if not (word.text.startswith("«") and word.text.endswith("»"))
    )


def _kind(picture: RenderedPicture, diagram: LaidOutDiagram, alias: str) -> BoxKind:
    return picture.boxes[alias].kind(element_aliases=diagram.instance_by_alias)


def _parent(picture: RenderedPicture, diagram: LaidOutDiagram, alias: str) -> str | None:
    """The grouping box *alias* is drawn in, past any type box: a layer box, a stated grouping, or none."""
    return next(
        (box for box in picture.boxes_around(alias) if _kind(picture, diagram, box) is not BoxKind.TYPE), None,
    )


def _drawn_directly_in(picture: RenderedPicture, diagram: LaidOutDiagram, box: str | None) -> Iterator[str]:
    """Every drawing of an instance whose own box is *box* (None: the canvas) — not one held by an element."""
    shapes = (*picture.elements.values(), *picture.boxes.values())
    yield from (shape.alias for shape in shapes if shape.alias in diagram.instance_by_alias and shape.inside == box)


def _of_type(picture: RenderedPicture, diagram: LaidOutDiagram, scope: str | None, element_type: str) -> set[str]:
    """The drawings of *element_type* standing in *scope*, directly or inside a type box there."""
    boxes_in_scope: list[str | None] = [scope, *[
        alias for alias in picture.boxes
        if _kind(picture, diagram, alias) is BoxKind.TYPE and _parent(picture, diagram, alias) == scope
    ]]
    return {
        drawing for box in boxes_in_scope for drawing in _drawn_directly_in(picture, diagram, box)
        if (kind := diagram.kinds.get(drawing)) is not None and kind.element_type == element_type
    }


def _type_entry(
    picture: RenderedPicture, diagram: LaidOutDiagram, alias: str, key: RuleKey, repeated: bool,
) -> Entry:
    members = set(_drawn_directly_in(picture, diagram, alias))
    element_type = key.path[-1].value
    exact = not repeated and members == _of_type(picture, diagram, _parent(picture, diagram, alias), element_type)
    label = _label(picture, alias)
    if exact:
        return {"label": label, GROUPING_RULE_KEY: {"type": element_type}}
    listed = [diagram.instance_by_alias[drawing] for drawing in _drawn_directly_in(picture, diagram, alias)]
    return {"label": label, GROUPING_MEMBERS_KEY: listed, GROUPING_BOX_KIND_KEY: "type"}


def _listed(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []


def _nested_under(groupings: list[Entry], grouping_id: str, entry: Entry) -> bool:
    """Put *entry* among the subgroups of the grouping *grouping_id*, at any depth; whether it was found."""
    for one in groupings:
        nested = one.get(GROUPING_SUBGROUPS_KEY)
        if one.get(GROUPING_ID_KEY) == grouping_id:
            one[GROUPING_SUBGROUPS_KEY] = [*(nested if isinstance(nested, list) else []), entry]
            return True
        if isinstance(nested, list) and _nested_under(nested, grouping_id, entry):
            return True
    return False


class WrittenDown(NamedTuple):
    """The groupings after a write-down; the boxes written down, as an answer names them; and the entry of
    `groupings` each became, by the rule key that addressed it while it was computed."""

    groupings: list[Entry]
    named: tuple[NamedBox, ...]
    by_rule_key: dict[str, Entry]


def boxes_written_down(
    picture: RenderedPicture, diagram: LaidOutDiagram, groupings: Sequence[Entry], kinds: frozenset[RuleKind],
) -> WrittenDown:
    """*groupings* with every computed box of *kinds* on *picture* written down as one of the diagram's own."""
    written: list[Entry] = copy.deepcopy(list(groupings))
    named: list[NamedBox] = []
    computed = list(computed_boxes(picture, diagram))
    repeats = Counter((_parent(picture, diagram, alias), key.path) for alias, key in computed)
    stated_ids = box_keys_by_alias(picture, diagram)
    new_by_alias: dict[str, Entry] = {}
    by_rule_key: dict[str, Entry] = {}
    for alias, key in computed:
        kind = key.path[-1].kind
        if kind not in kinds:
            continue
        if kind == "domain":
            entry: Entry = {"label": _label(picture, alias), GROUPING_RULE_KEY: {"domain": key.path[-1].value}}
            new_by_alias[alias] = by_rule_key[key.text] = entry
            written.append(entry)
            named.append(NamedBox.of(entry, kind))
            continue
        parent = _parent(picture, diagram, alias)
        entry = by_rule_key[key.text] = _type_entry(picture, diagram, alias, key, repeats[(parent, key.path)] > 1)
        named.append(NamedBox.of(entry, kind))
        if parent is not None and (host := new_by_alias.get(parent)) is not None:
            host.setdefault(GROUPING_SUBGROUPS_KEY, [])
            host[GROUPING_SUBGROUPS_KEY] = [*_listed(host[GROUPING_SUBGROUPS_KEY]), entry]
        elif parent is None or parent not in stated_ids or not _nested_under(written, stated_ids[parent], entry):
            written.append(entry)
    return WrittenDown(written, tuple(named), by_rule_key)
