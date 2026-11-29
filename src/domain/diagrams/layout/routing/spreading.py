"""Which port each end of a searched connector takes, once every connector has a first route.

Ends sharing a side of one element are spread along it (`ports.spread`), each towards the element at
its other end. Then each connector whose elements overlap across the sides its ends take is lined up
to run straight — at the middle of the overlap, or else where either end already is — wherever that
keeps both ends in their order along their sides and the ideal separation from every other end
there: a line bunched at the centre of a shared side and then jogging into a straight run that was
free is the picture this avoids. A stated port stays as stated, and a free end lines up with it.

Two elements facing each other across less than both their stubs can have ports of two different
connectors at one height, whose stubs then run into each other; nudging cannot part them, since a stub
does not move. Such a port is moved along its side by the ideal separation.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.layout_block import Side
from src.domain.diagrams.layout.orthogonal import half_up, leaves_level
from src.domain.diagrams.layout.route_quality import LINE_CLEARANCE
from src.domain.diagrams.layout.routing.lines import Lines
from src.domain.diagrams.layout.routing.ports import EndOnSide, Stub, across, facing_side, spread, stub_of
from src.domain.diagrams.layout.routing.scene import (
    IDEAL_SEPARATION,
    Connector,
    RoutedConnector,
    RoutingScene,
    run_for,
)

_Ports = dict[str, tuple[tuple[Side, float], tuple[Side, float]]]


def _ends_on_sides(
    scene: RoutingScene, connectors: Sequence[Connector], first: Mapping[str, RoutedConnector],
) -> list[EndOnSide]:
    ends: list[EndOnSide] = []
    for connector in connectors:
        routed = first.get(connector.key)
        if routed is None:
            continue
        for which, (port, stated, other) in enumerate((
            (routed.source_port, connector.source_port, connector.target),
            (routed.target_port, connector.target_port, connector.source),
        )):
            if stated is None:
                centre = scene.extent_of(other).centre
                element = connector.source if which == 0 else connector.target
                toward = centre.y if leaves_level(port.side) else centre.x
                ends.append(EndOnSide(connector.key, which, element, port.side, toward))
    return ends


def ports_spread(
    scene: RoutingScene, connectors: Sequence[Connector], first: Mapping[str, RoutedConnector],
) -> _Ports:
    """The port each end of *connectors* takes, by connector key, given the sides of its *first* route."""
    at = spread(_ends_on_sides(scene, connectors, first))
    ports: _Ports = {}
    for connector in connectors:
        routed = first.get(connector.key)
        if routed is None:
            continue
        ports[connector.key] = (
            (routed.source_port.side, at.get((connector.key, 0), routed.source_port.at)),
            (routed.target_port.side, at.get((connector.key, 1), routed.target_port.at)),
        )
    return _clear_of_facing(scene, connectors, lined_up(scene, connectors, ports))


def _along(extent: Extent, side: Side) -> tuple[float, float]:
    return (extent.top, extent.bottom) if leaves_level(side) else (extent.left, extent.right)


def _fraction(extent: Extent, side: Side, coordinate: float) -> float:
    low, high = _along(extent, side)
    return (coordinate - low) / (high - low)


def _coordinate(extent: Extent, side: Side, at: float) -> float:
    low, high = _along(extent, side)
    return low + at * (high - low)


def _keeps_its_place(coordinate: float, was: float, others: Sequence[float]) -> bool:
    """Whether an end moved from *was* to *coordinate* passes no other end on its side and keeps the
    ideal separation from each."""
    return all(
        abs(coordinate - other) >= IDEAL_SEPARATION and (coordinate < other) == (was < other) for other in others
    )


def _straight_at(
    scene: RoutingScene, connector: Connector, chosen: tuple[tuple[Side, float], tuple[Side, float]],
    on_sides: Mapping[tuple[str, Side], dict[tuple[str, int], float]],
) -> float | None:
    """The coordinate across at which *connector* runs straight, keeping its free ends' places; None where
    there is none. Tried at a stated end, else the middle of the overlap, else where either end is."""
    ends = (connector.source, connector.target)
    sides = (chosen[0][0], chosen[1][0])
    extents = (scene.extent_of(ends[0]), scene.extent_of(ends[1]))
    if facing_side(extents[0], extents[1]) != sides[0] or (overlap := across(*extents, sides)) is None:
        return None
    now = [_coordinate(extents[which], sides[which], chosen[which][1]) for which in (0, 1)]
    free = [which for which, port in enumerate((connector.source_port, connector.target_port)) if port is None]
    low, high = overlap
    margin = min(IDEAL_SEPARATION, (high - low) / 2)
    candidates = [now[1 - free[0]]] if len(free) == 1 else [
        half_up((low + high) / 2), *(half_up(min(max(coordinate, low + margin), high - margin)) for coordinate in now),
    ]
    return next((
        candidate for candidate in candidates
        if low <= candidate <= high and all(
            _keeps_its_place(candidate, now[which], [
                other for key, other in on_sides[(ends[which], sides[which])].items() if key != (connector.key, which)
            ])
            for which in free
        )
    ), None)


def lined_up(scene: RoutingScene, connectors: Sequence[Connector], ports: _Ports) -> _Ports:
    """*ports*, with each connector that can run straight between its elements moved to do so, in key order."""
    on_sides: dict[tuple[str, Side], dict[tuple[str, int], float]] = defaultdict(dict)
    for connector in connectors:
        for which, (side, at) in enumerate(ports.get(connector.key, ())):
            end = connector.source if which == 0 else connector.target
            on_sides[(end, side)][(connector.key, which)] = _coordinate(scene.extent_of(end), side, at)
    lined = dict(ports)
    for connector in sorted(connectors, key=lambda one: one.key):
        chosen = ports.get(connector.key)
        if chosen is None or (connector.source_port is not None and connector.target_port is not None):
            continue
        if (straight := _straight_at(scene, connector, chosen, on_sides)) is None:
            continue
        ends = (connector.source, connector.target)
        stated = (connector.source_port, connector.target_port)
        moved = [
            chosen[which] if stated[which] is not None
            else (chosen[which][0], _fraction(scene.extent_of(ends[which]), chosen[which][0], straight))
            for which in (0, 1)
        ]
        lined[connector.key] = (moved[0], moved[1])
        for which in (0, 1):
            on_sides[(ends[which], chosen[which][0])][(connector.key, which)] = straight
    return lined


def _stub(scene: RoutingScene, connector: Connector, which: int, choice: tuple[Side, float]) -> Stub:
    end = connector.source if which == 0 else connector.target
    return stub_of(scene.extent_of(end), choice[0], choice[1], run_for(connector.decorated[which]))


def _meets_earlier(stub: Stub, earlier: Lines) -> bool:
    level = stub.at.y == stub.end.y
    low, high = sorted((stub.at.x, stub.end.x) if level else (stub.at.y, stub.end.y))
    return any(min(high, end) > max(low, start)
               for _, start, end in earlier.spans_near(stub.at, stub.end, LINE_CLEARANCE + 1.0))


def _clear_of_facing(
    scene: RoutingScene, connectors: Sequence[Connector],
    ports: dict[str, tuple[tuple[Side, float], tuple[Side, float]]],
) -> dict[str, tuple[tuple[Side, float], tuple[Side, float]]]:
    """Keep both stubs of each connector clear of previously placed connectors."""
    earlier = Lines()
    for connector in sorted(connectors, key=lambda one: one.key):
        if connector.key not in ports:
            continue
        chosen = list(ports[connector.key])
        placed = []
        for which, (side, at) in enumerate(chosen):
            stub = _stub(scene, connector, which, (side, at))
            stated = (connector.source_port, connector.target_port)[which]
            if stated is None and _meets_earlier(stub, earlier):
                extent = scene.extent_of(connector.source if which == 0 else connector.target)
                length = extent.height if leaves_level(side) else extent.width
                for shift in (1, -1, 2, -2):
                    moved = at + shift * IDEAL_SEPARATION / length if length > 0 else at
                    trial = _stub(scene, connector, which, (side, moved))
                    if 0.0 < moved < 1.0 and not _meets_earlier(trial, earlier):
                        chosen[which], stub = (side, moved), trial
                        break
            placed.append(stub)
        ports[connector.key] = (chosen[0], chosen[1])
        for stub in placed:
            earlier.add(stub.at, stub.end)
    return ports
