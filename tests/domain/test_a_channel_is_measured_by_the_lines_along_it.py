"""A gap between boxes is read by the lines that run along it, and one too narrow for them is found.

The renderer's arrangement leaves gaps made for curves; the router lays lines along them, and where
more lines run along a gap than fit at nudging's spacing they end up along each other or along a
border, which no router can repair. The picture check (W384) reports such a gap over this one reading
of gaps (`channels`).
"""

from __future__ import annotations

from src.domain.diagrams.layout.channels import Channel, channels, parents_of, too_narrow
from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.routing.router import route_all
from src.domain.diagrams.layout.routing.scene import IDEAL_SEPARATION, Connector, RoutingScene

_LEFT, _RIGHT = Extent(0, 0, 200, 300), Extent(220, 0, 420, 300)


def _upright(x: float) -> tuple[Point, ...]:
    return (Point(x, -50), Point(x, 350))


def test_a_gap_is_measured_by_the_lines_that_run_along_it_not_those_crossing_it() -> None:
    along = [_upright(205), _upright(215)]
    crossing = [(Point(100, 150), Point(300, 150))]

    found = channels({"left": _LEFT, "right": _RIGHT}, [], [*along, *crossing])

    assert [(one.low, one.high, one.across, one.lines) for one in found] == [("left", "right", "x", 2)]


def test_a_gap_holds_its_lines_at_nudging_s_spacing_from_each_border_and_each_other() -> None:
    gap = Channel("left", "right", "x", 200, 220, 0, 300, lines=2)

    assert gap.wider_by == 3 * IDEAL_SEPARATION - 20 - 1  # a pixel of a layout's rounding allowed
    assert Channel("left", "right", "x", 200, 236, 0, 300, lines=2).wider_by == 0
    assert Channel("left", "right", "x", 200, 201, 0, 300, lines=0).wider_by == 0


def test_a_member_s_padding_no_line_runs_along_is_not_too_narrow() -> None:
    """W384 reported the 16 px PlantUML leaves between a member and its own box, "which 0 line(s)
    run along", on every laid-out picture: a line ending on the member's side faces the padding and
    crosses it straight, so nothing in the gap needs room."""
    boxes, members = {"box": Extent(0, 0, 300, 200)}, {"member": Extent(16, 40, 200, 120)}
    crossing = (Point(-100, 80), Point(16, 80))
    ends = [(Point(16, 80), 30.0)]

    found = channels(boxes, [], [crossing], members, ends)

    assert {(one.low, one.high, one.lines) for one in found if one.run} == {("box", "member", 0)}
    assert too_narrow(boxes, [], [crossing], members, ends) == []
    assert Channel("box", "member", "x", 0, 16, 40, 120, lines=0, run=30.0).wider_by == 0


def test_a_member_s_padding_a_line_runs_along_needs_room_for_the_run_out_of_it() -> None:
    boxes, members = {"box": Extent(0, 0, 300, 200)}, {"member": Extent(16, 40, 200, 120)}
    along = (Point(8, -50), Point(8, 250))
    ends = [(Point(16, 80), 30.0)]

    [narrow] = too_narrow(boxes, [], [along], members, ends)

    assert (narrow.low, narrow.high, narrow.lines) == ("box", "member", 1)
    assert narrow.wider_by == 30 + IDEAL_SEPARATION - 16 - 1


def test_a_gap_something_else_stands_in_is_no_channel() -> None:
    standing = Extent(202, 100, 218, 140)

    assert channels({"left": _LEFT, "right": _RIGHT}, [standing], [_upright(210)]) == []


def test_a_box_and_the_border_of_the_box_it_sits_in_face_each_other() -> None:
    boxes = {"outer": Extent(0, 0, 500, 400), "inner": Extent(20, 40, 480, 380)}

    found = {(one.low, one.high, one.across) for one in channels(boxes, [], [])}

    assert parents_of(boxes) == {"outer": None, "inner": "outer"}
    assert found == {("outer", "inner", "x"), ("inner", "outer", "x"), ("outer", "inner", "y"),
                     ("inner", "outer", "y")}


def test_the_strategy_overview_s_narrow_row_is_read_as_too_narrow_for_its_lines() -> None:
    """The defect that asked for this: lines from a row of capabilities to the row of resources and
    value streams below it all ran along the 32 px between the rows and the 27 px between the two
    lower boxes, so seven of them ran along each other or a border."""
    elements = {
        **{f"cap{index}": Extent(620 + index * 200, 580, 780 + index * 200, 620) for index in range(5)},
        "res0": Extent(60, 830, 240, 870), "res1": Extent(700, 830, 880, 870),
        "val0": Extent(1140, 830, 1320, 870), "val1": Extent(1800, 830, 1980, 870),
    }
    boxes = {
        "strategy": Extent(7, 364, 2133, 924), "capabilities": Extent(588, 536, 1624, 768),
        "resources": Extent(31, 800, 1092, 900), "values": Extent(1119, 800, 2109, 900),
    }
    pairs = [(f"cap{index}", end) for index in range(5) for end in ("res0", "res1", "val0", "val1")]
    connectors = [Connector(f"r{number}", source, target) for number, (source, target) in enumerate(pairs)]
    scene = RoutingScene(elements=elements, boxes=boxes)
    before = route_all(scene, connectors)
    assert too_narrow(boxes, list(elements.values()), [routed.course for routed in before.routes.values()])
