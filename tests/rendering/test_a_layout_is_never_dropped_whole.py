"""A stored layout is applied as far as it can be, and what cannot be is named with its cause.

A layout that left one relation no route used to cost every position it stated: the diagram was
drawn in PlantUML's own arrangement, the write answered `valid`, and the warning listed relations
without the placement that closed their way — an element placed inside another's rectangle that the
diagram does not draw as its part. And a dry run of the same write joined the layout to nothing, so
it judged another picture than the one the write then stored.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.diagram_identities import alias_by_instance
from src.application.modeling.diagram_layout_statement import laid_out_diagram
from src.application.verification._verifier_rules_rendered_picture import DrawnForSource, RenderedPictureRule
from src.domain.artifact_id import stable_id
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.relation_without_route import straight_between
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rendering.laid_out_rendering import Finishing, finished_picture
from src.infrastructure.rendering.layout.composer import Composed, compose
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.stated_aliases import aliases_stated_at
from tests.support.rendered_pictures import RenderedModel, plantuml_available

pytestmark = [
    pytest.mark.skipif(not plantuml_available(), reason="PlantUML is not installed"),
    # A worker that has loaded tests/tools has the picture's rules switched off; these tests are about them.
    pytest.mark.usefixtures("plantuml_syntax_check"),
]

_SCENE = "top-to-bottom"
#: Where the customer is put, clear of everything else the scene draws, and how large it is drawn.
_AWAY, _WIDE, _TALL = 1500, 400, 300


def _picture(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture
    return picture


def _with_the_broker_inside_the_customer(model: RenderedModel) -> dict[str, object]:
    """The scene's frontmatter with every element placed as drawn, except that the customer is set apart
    and enlarged, and the broker — which no relation makes its part — is placed inside its rectangle."""
    frontmatter = dict(parse_frontmatter(Path(model.scenes[_SCENE].path).read_text(encoding="utf-8")))
    picture = _picture(model.scenes[_SCENE].svg)
    elements: dict[str, dict[str, int]] = {}
    for instance, alias in alias_by_instance(frontmatter, aliases_stated_at(model.repo)).items():
        if alias in picture.elements:
            extent = picture.elements[alias].extent
            elements[instance] = {"x": round(extent.left), "y": round(extent.top)}
    customer = elements[stable_id(model.ids["customer"])]
    customer.update(x=customer["x"] + _AWAY, w=_WIDE, h=_TALL)
    elements[stable_id(model.ids["broker"])].update(x=customer["x"] + 60, y=customer["y"] + 120)
    return {**frontmatter, "layout": {"elements": elements}}


def _composed(model: RenderedModel, frontmatter: dict[str, object]) -> Composed:
    diagram = laid_out_diagram(frontmatter, process_runtime_catalogs().ontology, aliases_stated_at(model.repo))
    assert diagram is not None
    composed = compose(model.scenes[_SCENE].svg, diagram)
    assert isinstance(composed, Composed), composed
    return composed


def test_a_relation_without_a_route_costs_no_element_its_place(rendered_model_original: RenderedModel) -> None:
    model = rendered_model_original
    frontmatter = _with_the_broker_inside_the_customer(model)
    stated = frontmatter["layout"]["elements"]  # type: ignore[index]
    composed = _composed(model, frontmatter)
    drawn = _picture(composed.svg)

    for nickname in ("broker", "customer", "orders", "clerk"):
        extent, placed = drawn.elements[model.alias(nickname)].extent, stated[stable_id(model.ids[nickname])]
        assert (extent.left, extent.top) == pytest.approx((placed["x"], placed["y"]), abs=0.01), nickname


def test_the_relation_is_named_with_what_its_end_is_placed_over(rendered_model_original: RenderedModel) -> None:
    model = rendered_model_original
    composed = _composed(model, _with_the_broker_inside_the_customer(model))

    assert [one.ends for one in composed.without_route] == [(model.alias("orders"), model.alias("broker"))] or [
        one.ends for one in composed.without_route
    ] == [(model.alias("broker"), model.alias("orders"))]
    only = composed.without_route[0]
    assert only.placed_over == (("Broker", "Customer Placing An Order"),)
    assert "Broker is placed over Customer Placing An Order, which does not hold it" in only.said()


def test_the_relation_is_drawn_as_one_straight_line_between_its_ends(rendered_model_original: RenderedModel) -> None:
    model = rendered_model_original
    drawn = _picture(_composed(model, _with_the_broker_inside_the_customer(model)).svg)
    joining = [one for one in drawn.relations if set(one.ends) == {model.alias("orders"), model.alias("broker")}]

    assert len(joining) == 1
    assert len(joining[0].course) == 2  # noqa: PLR2004 — one run, from one end to the other


def test_the_write_says_so_and_stores_the_picture_as_laid_out(rendered_model: RenderedModel) -> None:
    model = rendered_model
    frontmatter = _with_the_broker_inside_the_customer(model)
    stated = frontmatter["layout"]["elements"][stable_id(model.ids["broker"])]  # type: ignore[index]

    written = mcp.artifact_edit_diagram(
        artifact_id=str(frontmatter["artifact-id"]), layout=frontmatter["layout"], dry_run=False,
        repo_root=str(model.repo),
    )

    assert written["wrote"], written
    assert not [warning for warning in written["warnings"] if "automatic arrangement" in warning]
    no_route = [issue for issue in written["verification"]["issues"] if issue["code"] == "W383"]
    assert len(no_route) == 1
    assert "Broker is placed over Customer Placing An Order" in no_route[0]["message"]
    assert "drawn as one straight line" in no_route[0]["message"]
    path = Path(model.scenes[_SCENE].path)
    stored = _picture((path.parents[1] / "rendered" / f"{path.stem}.svg").read_text(encoding="utf-8"))
    broker = stored.elements[model.alias("broker")].extent
    assert (broker.left, broker.top) == pytest.approx((stated["x"], stated["y"]), abs=0.01)


def test_a_dry_run_judges_the_picture_the_write_stores(rendered_model: RenderedModel) -> None:
    model = rendered_model
    frontmatter = _with_the_broker_inside_the_customer(model)
    call = {
        "artifact_id": str(frontmatter["artifact-id"]), "layout": frontmatter["layout"], "repo_root": str(model.repo),
    }

    previewed = mcp.artifact_edit_diagram(**call, dry_run=True)
    written = mcp.artifact_edit_diagram(**call, dry_run=False)

    def findings(answer: dict[str, object]) -> list[tuple[str, str]]:
        return [(issue["code"], issue["message"]) for issue in answer["verification"]["issues"]]  # type: ignore[index]

    assert "W383" in {code for code, _message in findings(previewed)}
    assert findings(previewed) == findings(written)


def test_a_picture_that_cannot_be_read_keeps_plantuml_s_and_says_why(rendered_model_original: RenderedModel) -> None:
    model = rendered_model_original
    frontmatter = _with_the_broker_inside_the_customer(model)
    diagram = laid_out_diagram(frontmatter, process_runtime_catalogs().ontology, aliases_stated_at(model.repo))
    not_a_picture = "<svg xmlns='http://www.w3.org/2000/svg'/>"

    drawn, warnings = finished_picture(not_a_picture, Finishing(laid_out=diagram))

    assert drawn == not_a_picture
    assert len(warnings) == 1 and "automatic arrangement" in warnings[0] and "could not be applied (" in warnings[0]


def test_a_layout_that_was_not_applied_is_a_finding_of_its_own() -> None:
    """The verifier said nothing of it: a later verification of a diagram drawn in its automatic
    arrangement, against a layout it states, read as a clean laid-out diagram."""
    rule = RenderedPictureRule(
        read=read_rendered_picture,
        drawn=lambda svg, _loc: DrawnForSource(svg, layout_not_applied="a drawing it cannot place again"),
    )

    issues = rule.check("<svg xmlns='http://www.w3.org/2000/svg'/>", "diagram-catalog/diagrams/ARC@1.x.a.puml")

    assert [issue.code for issue in issues] == ["W389"]
    assert "a drawing it cannot place again" in issues[0].message
    assert "automatic arrangement" in issues[0].message


def test_two_shapes_over_each_other_are_still_joined_by_a_line_of_two_points() -> None:
    whole, part = Extent(0, 0, 400, 300), Extent(60, 120, 160, 160)
    same = Extent(0, 0, 100, 40)

    for first, second in ((whole, part), (same, same), (Extent(0, 0, 100, 40), Extent(300, 200, 400, 240))):
        start, end = straight_between(first, second)
        assert start != end
