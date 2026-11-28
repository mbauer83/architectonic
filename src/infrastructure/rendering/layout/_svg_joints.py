"""The shapes a class picture draws loose in its drawing layer: an n-ary association's diamond, and the point
an association class's dashed line meets its association at.

PlantUML draws these without a group of their own — a `<polygon>` or a small `<ellipse>` straight in the layer
— and the links that end at one name it by a group `id` nothing carries. So a joint is found from the links:
the loose outline one of their lines ends on, and called by the alias the line's own `id` spells beside the
alias of its other end (`_a-_nx`, `_d-to-_nx`, `apoint23-_t`). Every link naming the joint must agree on
both, or the picture is unreadable: a shape read from a guess is a shape harvested into a layout wrongly.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from xml.etree.ElementTree import Element  # the type only; input is parsed by defusedxml

from src.domain.diagrams.layout.geometry import Extent
from src.infrastructure.rendering.layout._svg_drawing import Unreadable, outline_extent, path_course, tag_of

#: How far a line may stop short of the joint it ends at.
_REACH = 3.0

#: The words PlantUML sets between two aliases in a link's id, for each way the link was declared.
_JOINING_WORDS = ("to-", "backto-", "")


@dataclass(frozen=True)
class Joint:
    """A loose outline a link ends on, by the alias the links call it."""

    alias: str
    group_id: str
    drawing: Element
    extent: Extent


def _other_alias(line_id: str, known: str) -> str | None:
    """The alias *line_id* spells beside *known*, the alias of the link's other end."""
    if line_id.startswith(known + "-"):
        rest = line_id[len(known) + 1 :]
        return next((rest[len(word) :] for word in _JOINING_WORDS if word and rest.startswith(word)), rest) or None
    for word in _JOINING_WORDS:
        tail = f"-{word}{known}"
        if line_id.endswith(tail) and len(line_id) > len(tail):
            return line_id[: -len(tail)]
    return None


def _the_line(group: Element) -> Element:
    lines = [child for child in group if tag_of(child) == "path" and child.get("id")]
    if len(lines) != 1:
        raise Unreadable(f"a relation drawn with {len(lines)} lines of its own")
    return lines[0]


def _ended_on(line: Element, loose: Sequence[tuple[Element, Extent]]) -> tuple[Element, Extent]:
    course = path_course(line)[1]
    ends = (course[0], course[-1]) if course else ()
    touched = [
        (drawing, extent) for drawing, extent in loose
        if any(extent.distance_to(end) <= _REACH for end in ends)
    ]
    if len(touched) != 1:
        raise Unreadable(f"a relation ending at a shape it draws loose, touching {len(touched)} loose outlines")
    return touched[0]


def read_joints(
    links: Sequence[Element], loose: Sequence[Element], alias_by_group_id: Mapping[str, str]
) -> dict[str, Joint]:
    """Each loose shape a link ends on, by the group id the links name it by. Raises `Unreadable`."""
    outlines = [(drawing, outline_extent(drawing)) for drawing in loose if tag_of(drawing) in ("polygon", "ellipse")]
    joints: dict[str, Joint] = {}
    for link in links:
        ends = (link.get("data-entity-1"), link.get("data-entity-2"))
        for group_id, other in (ends, ends[::-1]):
            if group_id is None or group_id in alias_by_group_id:
                continue
            known = alias_by_group_id.get(other or "")
            line = _the_line(link)
            alias = _other_alias(line.get("id") or "", known) if known else None
            if alias is None:
                raise Unreadable(f"a relation ending at {group_id!r}, which no drawn shape carries")
            drawing, extent = _ended_on(line, outlines)
            joint = Joint(alias, group_id, drawing, extent)
            if joints.setdefault(group_id, joint) != joint:
                raise Unreadable(f"the links ending at {group_id!r} disagree about what it is")
    return joints
