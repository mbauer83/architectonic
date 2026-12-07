"""New members are placed beside their already placed neighbours; boxes follow their members."""

from dataclasses import replace

from src.domain.diagrams.layout.box_aliases import domain_box_alias
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.laid_out_diagram import DrawnKind, LaidOutDiagram
from src.domain.diagrams.layout.layout_block import Layout, Placed
from src.domain.diagrams.layout.rendered_picture import DrawnBox, DrawnElement, RenderedPicture
from src.infrastructure.rendering.layout.membership_placement import with_new_members


def test_neighbours_new_ruled_box_and_orphaned_stacking():
    alias = domain_box_alias("business")
    old_box = "rule:domain=application"
    original = Layout(
        elements={"left": Placed(0, 0), "right": Placed(400, 0)}, boxes={old_box: Placed(20, 30)}, z={old_box: 1},
    )
    area = Extent(0, 0, 80, 40)
    shapes = {k: DrawnElement(k, area, alias) for k in ("left", "right", "new")}
    picture = RenderedPicture(area, shapes, {alias: DrawnBox(alias, Extent(-10, -20, 90, 55), None)}, ())
    diagram = LaidOutDiagram(
        original, {k: k for k in shapes}, relations={"l": ("new", "left"), "r": ("right", "new")},
        kinds={k: DrawnKind("business", "role") for k in shapes},
    )
    result = with_new_members(picture, diagram, frozenset({"new"}))
    assert result.elements == {**original.elements, "new": Placed(200, 0)}
    assert set(result.boxes) == {"rule:domain=business"}
    assert not result.z
    close = with_new_members(picture, replace(diagram, relations={"l": ("left", "new")}), frozenset({"new"}))
    assert close.elements["new"] != original.elements["left"]
    place = close.elements["new"]
    assert Extent(place.x, place.y, place.x + 80, place.y + 40).overlap_with(area) is None


def test_a_new_member_cannot_close_a_retained_relations_only_stated_port():
    from src.domain.diagrams.layout.layout_block import Port, Route, Side
    from src.domain.diagrams.layout.rendered_picture import DrawnRelation, EndMark, MarkShape
    from src.infrastructure.rendering.layout.arrangement import arrange

    shapes = {k: DrawnElement(k, Extent(0, top, 80, top + 40), None)
              for k, top in (("process", -240), ("service", 0), ("new", -70))}
    head = EndMark(MarkShape.POLYGON, (), True)
    r = DrawnRelation(("process", "service"), "association", (), (), second_marks=(head,))
    picture = RenderedPicture(Extent(-100, -300, 300, 200), shapes, {}, (r,))
    route = Route(target=Port(Side.TOP, 0.5))
    key = "process---service@@association"
    layout = Layout(elements={"process": Placed(0, -240), "service": Placed(0, 0)}, relations={key: route})
    diagram = LaidOutDiagram(layout, {k: k for k in shapes}, relations={key: r.ends})
    placed = with_new_members(picture, diagram, frozenset({"new"}))
    assert placed.elements["process"] == layout.elements["process"]
    assert placed.elements["service"] == layout.elements["service"]
    assert not arrange(picture, replace(diagram, layout=placed)).unroutable


def _crowded(monkeypatch, outcomes):
    """A picture whose new member has the clear positions *outcomes* names, each blocking the routes it maps to;
    where it is first put blocks routes 0 and 1."""
    import src.infrastructure.rendering.layout.membership_placement as placement

    area = Extent(0, 0, 80, 40)
    shapes = {k: DrawnElement(k, area, None) for k in ("old", "new")}
    from src.domain.diagrams.layout.rendered_picture import DrawnRelation

    lines = tuple(DrawnRelation(("old", "new"), "association", (), ()) for _ in range(2))
    picture = RenderedPicture(Extent(-500, -500, 500, 500), shapes, {}, lines)
    diagram = LaidOutDiagram(Layout(elements={"old": Placed(0, 0)}), {k: k for k in shapes}, relations={})
    tried: list[int] = []

    def positions(*_args):
        for left in outcomes:
            tried.append(left)
            yield Placed(left, 300)

    def blocked(_picture, _diagram, layout):
        place = layout.elements.get("new")
        return set(outcomes.get(place.x, {0, 1})) if place is not None and place.y == 300 else {0, 1}

    monkeypatch.setattr(placement, "_clear_positions", positions)
    monkeypatch.setattr(placement, "_blocked", blocked)
    monkeypatch.setattr(placement, "_fit_boxes", lambda _p, _d, _k, layout: layout)
    return picture, diagram, tried


def test_a_position_that_clears_every_route_is_found_after_one_that_only_improves(monkeypatch):
    """B179: the search kept the first position that blocked fewer routes and stopped, so a later position that
    blocked none was never tried and the member was refused."""
    picture, diagram, _ = _crowded(monkeypatch, {100: {0, 1}, 150: {1}, 200: set()})

    placed = with_new_members(picture, diagram, frozenset({"new"}))

    assert placed.elements["new"] == Placed(200, 300)


def test_the_positions_tried_for_a_member_are_bounded(monkeypatch):
    import pytest

    from src.infrastructure.rendering.layout.membership_placement import TRIALS_PER_MEMBER

    picture, diagram, tried = _crowded(monkeypatch, {left: {0} for left in range(1000, 1000 + 4 * TRIALS_PER_MEMBER)})

    with pytest.raises(ValueError, match="No clear placement"):
        with_new_members(picture, diagram, frozenset({"new"}))
    # The first position is taken before the search; the search then tries at most the bound.
    assert len(tried) <= 1 + TRIALS_PER_MEMBER
