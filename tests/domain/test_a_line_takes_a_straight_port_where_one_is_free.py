"""A line takes a straight port where one is free, though it shares its side with another.

The router spread the ends sharing one side of an element evenly along it, by where their other
ends lie, and lined a connector up to run straight only where both its ends had their sides to
themselves. Two lines from one element's bottom to two elements below it, each under a different
part of it, therefore left at a third and two thirds of the side and jogged into the elements they
reached, though each could have run straight down (Resource Investment Map's first takeover). Now a
connector whose elements overlap across is lined up wherever that keeps its ends in their order and
the ideal separation from every other end on their sides.
"""

from __future__ import annotations

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.layout_block import Port, Side
from src.domain.diagrams.layout.routing.router import route_all
from src.domain.diagrams.layout.routing.scene import IDEAL_SEPARATION, Connector, RoutingScene

_TOP = Extent(100, 0, 500, 60)


def test_two_lines_sharing_a_side_each_run_straight_to_the_element_below_them() -> None:
    elements = {"top": _TOP, "left": Extent(60, 300, 220, 360), "right": Extent(400, 300, 560, 360)}

    result = route_all(RoutingScene(elements=elements), [Connector("a", "top", "left"), Connector("b", "top", "right")])

    assert {key: len(routed.course) for key, routed in result.routes.items()} == {"a": 2, "b": 2}
    assert result.routes["a"].course[0].x < result.routes["b"].course[0].x


def test_lines_to_one_element_below_keep_their_order_and_their_separation() -> None:
    elements = {"top": _TOP, "below": Extent(200, 300, 400, 360)}
    connectors = [Connector(key, "top", "below") for key in ("a", "b", "c")]

    result = route_all(RoutingScene(elements=elements), connectors)

    starts = sorted(routed.course[0].x for routed in result.routes.values())
    assert all(later - earlier >= IDEAL_SEPARATION for earlier, later in zip(starts, starts[1:], strict=False))
    assert all(len(routed.course) == 2 for routed in result.routes.values())  # noqa: PLR2004


def test_a_free_end_lines_up_with_a_stated_one_and_the_stated_one_stays() -> None:
    elements = {"top": _TOP, "below": Extent(150, 300, 450, 360)}
    stated = Port(Side.BOTTOM, 0.25)

    result = route_all(RoutingScene(elements=elements), [Connector("a", "top", "below", source_port=stated)])

    assert result.routes["a"].source_port == stated
    assert len(result.routes["a"].course) == 2  # noqa: PLR2004
