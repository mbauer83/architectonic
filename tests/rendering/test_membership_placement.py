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

    def blocked(_picture, _diagram, layout, _new):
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


def _two_domains():
    """A hand arrangement of two domains, neither box stated, and a new application member related to both
    business elements: the mean of its neighbours lies inside the business box as it stands."""
    business, application = domain_box_alias("business"), domain_box_alias("application")
    drawn = {"a": (0, 0, business), "b": (100, 0, business), "c": (0, 200, application), "n": (100, 200, application)}
    shapes = {k: DrawnElement(k, Extent(x, y, x + 80, y + 40), inside) for k, (x, y, inside) in drawn.items()}
    boxes = {business: DrawnBox(business, Extent(-10, -20, 190, 55), None),
             application: DrawnBox(application, Extent(-10, 180, 190, 255), None)}
    picture = RenderedPicture(Extent(-50, -50, 600, 600), shapes, boxes, ())
    layout = Layout(elements={"a": Placed(0, 0), "b": Placed(300, 0), "c": Placed(0, 300)})
    diagram = LaidOutDiagram(
        layout, {k: k for k in shapes}, relations={"na": ("n", "a"), "nb": ("n", "b")},
        kinds={k: DrawnKind("business" if k in "ab" else "application", "role") for k in shapes},
    )
    return picture, diagram


def test_a_new_member_is_not_placed_inside_an_automatic_box_it_is_not_drawn_in():
    """B179: candidate positions kept clear of the other elements only, so a new member was placed inside a
    domain box the layout does not state — which stands wherever its members do — and the box was drawn over it."""
    from src.infrastructure.rendering.layout.box_fitting import fitted_boxes

    picture, diagram = _two_domains()

    placed = with_new_members(picture, diagram, frozenset({"n"}))

    where = placed.elements["n"]
    new = Extent(where.x, where.y, where.x + 80, where.y + 40)
    standing = fitted_boxes(picture, {"a": Extent(0, 0, 80, 40), "b": Extent(300, 0, 380, 40)}, lambda _alias: None)
    assert new.overlap_with(standing[domain_box_alias("business")]) is None


def test_a_box_none_of_whose_members_is_placed_stands_nowhere():
    from src.infrastructure.rendering.layout.box_fitting import fitted_boxes

    picture, _diagram = _two_domains()

    standing = fitted_boxes(picture, {"a": Extent(0, 0, 80, 40)}, lambda _alias: None)

    assert set(standing) == {domain_box_alias("business")}
    assert standing[domain_box_alias("business")] == Extent(-10, -20, 90, 55), "padded as drawn, b not yet placed"


def test_the_positions_tried_stop_when_the_time_budget_is_spent(monkeypatch):
    """B179: under label markers a preview tried every position of every member for 40 s and more, holding the
    server while it routed. The search stops at the budget and refuses by name with what it found."""
    import pytest

    from src.infrastructure.rendering.layout.membership_placement import PLACEMENT_SECONDS

    picture, diagram, tried = _crowded(monkeypatch, {left: {0} for left in range(1000, 1010)})
    now = iter(float(second) for second in range(0, 1000, int(PLACEMENT_SECONDS)))

    with pytest.raises(ValueError, match="No clear placement"):
        with_new_members(picture, diagram, frozenset({"new"}), clock=lambda: next(now))
    # The first position is taken before the search; the clock passes the budget on the search's second look.
    assert len(tried) <= 3


def test_an_addition_is_not_refused_for_a_route_the_arrangement_already_draws_across_a_member():
    """B179: a stated course drawn across a retained member — as every stated course of one view was once label
    markers made its elements taller — refused every addition, though no added member touched it."""
    from src.domain.diagrams.layout.layout_block import Port, Route, Side
    from src.domain.diagrams.layout.rendered_picture import DrawnRelation

    shapes = {k: DrawnElement(k, Extent(left, top, left + 80, top + 40), None)
              for k, left, top in (("p", 0, 0), ("r", 0, 150), ("q", 0, 300), ("n", 400, 300))}
    across = DrawnRelation(("p", "q"), "association", (), ())
    beside = DrawnRelation(("n", "q"), "association", (), ())
    picture = RenderedPicture(Extent(-100, -100, 600, 500), shapes, {}, (across, beside))
    key = "p---q@@association"
    route = Route(source=Port(Side.BOTTOM, 0.5), target=Port(Side.TOP, 0.5), via=((40, 170),))
    layout = Layout(elements={k: Placed(0, top) for k, top in (("p", 0), ("r", 150), ("q", 300))},
                    relations={key: route})
    diagram = LaidOutDiagram(layout, {k: k for k in shapes}, relations={key: across.ends, "n---q": beside.ends})

    placed = with_new_members(picture, diagram, frozenset({"n"}))

    assert "n" in placed.elements
    assert placed.relations[key] == route
