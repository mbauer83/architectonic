"""Place newly drawn instances beside their neighbours and fit new boxes to the resulting picture."""

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from itertools import islice
from math import ceil, floor
from statistics import mean

from src.domain.diagrams.authored_groupings import is_rule_key
from src.domain.diagrams.layout.attachment import elements_crossed
from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import Layout, Placed
from src.domain.diagrams.layout.layout_checks import placed_extent
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.layout.route_quality import END_RUN
from src.domain.diagrams.layout.routing.router import route_all
from src.domain.diagrams.layout.routing.scene import Connector, RoutingScene
from src.infrastructure.rendering.layout.arrangement import routing_input
from src.infrastructure.rendering.layout.box_fitting import fitted_boxes
from src.infrastructure.rendering.layout.box_identities import box_keys_by_alias

#: How many clear positions are tried for each new member before the best of them is kept.
TRIALS_PER_MEMBER = 24

#: How long the positions of all new members are tried for, in seconds. Each trial routes the whole picture,
#: and on a large picture drawn with label markers 24 trials a member took 40 s and more: the preview is asked
#: on every addition the canvas makes, and its routing holds the server's interpreter while it runs. Past the
#: budget the best position found is kept, and a route it still blocks refuses the addition by name.
PLACEMENT_SECONDS = 8.0


def _clear_positions(
    centre: Point, drawn: Extent, occupied: list[Extent], group: Extent | None, foreign: Sequence[Extent] = (),
) -> Iterator[Placed]:
    """Positions clear of *occupied*, best first: inside *group* where it can be, then inside as few of the
    *foreign* boxes — boxes the member is not drawn in — as can be, then nearest *centre*."""
    x, y = round(centre.x - drawn.width / 2), round(centre.y - drawn.height / 2)
    # Start as near the neighbour mean as the existing group allows. Expanding a
    # grouping moves its border and title and can cover an entirely unrelated endpoint.
    gx = round(min(max(x, group.left), group.right - drawn.width)) if group else x
    gy = round(min(max(y, group.top), group.bottom - drawn.height)) if group else y
    candidates = {(x, y), (gx, gy)}
    for box in (*occupied, *foreign):
        left, right = floor(box.left - END_RUN - drawn.width), ceil(box.right + END_RUN)
        above, below = floor(box.top - END_RUN - drawn.height), ceil(box.bottom + END_RUN)
        candidates.update(((left, gy), (right, gy), (gx, above), (gx, below),
                           (left, round(box.top)), (right, round(box.top)),
                           (round(box.left), above), (round(box.left), below)))

    def preference(point: tuple[int, int]) -> tuple[float, int, float, tuple[int, int]]:
        left, top = point
        growth = 0.0 if group is None else (
            max(0, group.left - left) + max(0, left + drawn.width - group.right)
            + max(0, group.top - top) + max(0, top + drawn.height - group.bottom)
        )
        area = Extent(left, top, left + drawn.width, top + drawn.height)
        inside = sum(area.overlap_with(box) is not None for box in foreign)
        return growth, inside, (left - x)**2 + (top - y)**2, point

    for left, top in sorted(candidates, key=preference):
        area = Extent(left - END_RUN, top - END_RUN, left + drawn.width + END_RUN, top + drawn.height + END_RUN)
        if all(area.overlap_with(box) is None for box in occupied):
            yield Placed(left, top)


def with_new_members(
    picture: RenderedPicture, diagram: LaidOutDiagram, new: frozenset[str], *,
    clock: Callable[[], float] = time.monotonic,
) -> Layout:
    """*diagram*'s layout with each *new* member placed beside its neighbours and every box fitted again.

    Raises ValueError naming a route the added members block where no position tried clears it: every clear
    position of a member is tried up to `TRIALS_PER_MEMBER`, and all of them within `PLACEMENT_SECONDS`.
    """
    deadline = clock() + PLACEMENT_SECONDS
    layout = diagram.layout
    keys = box_keys_by_alias(picture, diagram)
    present_boxes = set(keys.values())
    orphaned = frozenset(k for k in (*layout.boxes, *layout.z) if is_rule_key(k) and k not in present_boxes)
    layout = layout.without(boxes=orphaned)
    elements = dict(layout.elements)
    by_key = {key: alias for alias, key in diagram.instance_by_alias.items()}
    drawn = {key: extent for key, alias in by_key.items() if (extent := picture.extent_of(alias)) is not None}
    occupied = {key: placed_extent(place, (drawn[key].width, drawn[key].height)) or drawn[key]
                for key, place in elements.items() if key in drawn}
    occupied.update({key: extent for key, extent in drawn.items() if key not in new and key not in occupied})
    def choices(key: str, centre: Point, size: Extent) -> Iterator[Placed]:
        alias = by_key[key]
        ancestors = tuple(picture.boxes_around(alias))
        boxes = _boxes_standing(picture, layout, keys, {by_key[other]: box for other, box in occupied.items()
                                                       if other != key})
        apart = [box for other, box in occupied.items() if other != key and by_key[other] not in ancestors
                 and alias not in picture.boxes_around(by_key[other])]
        # A box the member is not drawn inside is the last place to put it, whether the layout states the box
        # or the box is automatic and stands only where its members do. Not refused there: over a hand
        # arrangement automatic boxes may cover most of the free space, and the routes decide.
        foreign = [box for other, box in boxes.items()
                   if other not in ancestors and alias not in picture.boxes_around(other)]
        group = next((boxes[parent] for parent in ancestors if parent in boxes), None)
        return _clear_positions(centre, size, apart, group, foreign)

    for key in sorted(new & drawn.keys() - elements.keys()):
        alias = by_key[key]
        neighbours = {diagram.instance_by_alias[b if a == alias else a]
                      for a, b in diagram.relations.values() if alias in (a, b)}
        centres = [occupied[n].centre for n in sorted(neighbours & occupied.keys())]
        centre = Point(mean(c.x for c in centres), mean(c.y for c in centres)) if centres else drawn[key].centre
        place = next(choices(key, centre, drawn[key]))
        elements[key] = place
        occupied[key] = Extent(place.x, place.y, place.x + drawn[key].width, place.y + drawn[key].height)
    layout = replace(layout, elements=elements)
    fitted = _fit_boxes(picture, diagram, keys, layout)
    added = frozenset(by_key[key] for key in new if key in by_key)
    if not new or not (blocked := _blocked(picture, diagram, fitted, added)):
        return fitted

    # The preview or the patch may already supply a position for a new member. Check
    # those positions too. Retained members and explicitly stated routes stay fixed.
    # Every clear position of a member is tried, up to a bound, and the one that leaves the
    # fewest routes blocked is kept before the next member is tried: stopping at the first
    # that improved left most positions untried. Each trial routes the whole picture, so the
    # bound is what keeps a preview's time in proportion to the picture rather than open-ended.
    for key in sorted(new & drawn.keys()):
        current = elements[key]
        size = placed_extent(current, (drawn[key].width, drawn[key].height))
        assert size is not None
        best: tuple[set[int], Placed] | None = None
        for position in islice(choices(key, size.centre, size), TRIALS_PER_MEMBER):
            if clock() > deadline:
                break
            if (position.x, position.y) == (current.x, current.y):
                continue
            candidate = replace(current, x=position.x, y=position.y)
            trial = replace(layout, elements={**elements, key: candidate})
            fitted = _fit_boxes(picture, diagram, keys, trial)
            remaining = _blocked(picture, diagram, fitted, added)
            if not remaining:
                return fitted
            if len(remaining) < len(best[0] if best else blocked):
                best = (remaining, candidate)
        if best is not None:
            blocked, elements[key] = best
            occupied[key] = Extent(best[1].x, best[1].y, best[1].x + size.width, best[1].y + size.height)
    names = [picture.label_of(end) or end for end in picture.relations[min(blocked)].ends]
    raise ValueError(f"No clear placement for the added members preserves the route between {' and '.join(names)}.")


def _boxes_standing(
    picture: RenderedPicture, layout: Layout, keys: Mapping[str, str], placed: Mapping[str, Extent],
) -> dict[str, Extent]:
    """Each box where it stands around the shapes *placed* so far, by alias: by the box rule, and taking in
    what the layout states for it. A box none of whose members is placed yet stands nowhere."""
    def stated(alias: str) -> Extent | None:
        statement = layout.boxes.get(keys.get(alias, ""))
        return placed_extent(statement) if statement is not None else None

    return fitted_boxes(picture, placed, stated)


def _blocked(picture: RenderedPicture, diagram: LaidOutDiagram, layout: Layout, new: frozenset[str]) -> set[int]:
    """The routes the members *new* (by alias) block where *layout* places them, by the picture's index.

    Only what they block: a route the arrangement cannot draw without them — a course its own members were
    already drawn across, a route no search reaches — is the arrangement's, and refusing an addition for it
    refused every addition to that diagram (under label markers, every one of 79 neighbours of one view).
    """
    asked = routing_input(picture, replace(diagram, layout=layout))
    blocked = {int(index) for index in route_all(asked.scene, asked.connectors).unroutable}
    blocked -= _unroutable_without(asked.scene, asked.connectors, new)
    # A pinned course bypasses the search. A new shape still cannot sit across it.
    blocked.update(index for index, course in asked.stated.items()
                   if new & set(elements_crossed(course, asked.scene.elements, picture.relations[index].ends)))
    return blocked


def _unroutable_without(scene: RoutingScene, connectors: Sequence[Connector], new: frozenset[str]) -> set[int]:
    """The routes the arrangement leaves unroutable with the members *new* not drawn at all."""
    kept = [connector for connector in connectors if not {connector.source, connector.target} & new]
    elements = {alias: extent for alias, extent in scene.elements.items() if alias not in new}
    return {int(index) for index in route_all(replace(scene, elements=elements), kept).unroutable}


def _fit_boxes(
    picture: RenderedPicture, diagram: LaidOutDiagram, keys: Mapping[str, str], layout: Layout,
) -> Layout:
    scene = routing_input(picture, replace(diagram, layout=layout)).scene
    boxes = dict(layout.boxes)
    for alias, key in keys.items():
        if key not in boxes:
            extent = scene.boxes[alias]
            boxes[key] = Placed(round(extent.left), round(extent.top), ceil(extent.width), ceil(extent.height))
    return replace(layout, boxes=boxes)
