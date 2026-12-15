"""A part nested in a container drawn in the same box of the diagram's own is drawn inside it (owner, 0.14.0).

A relation is a fact in the model; a line between two elements and one element nested in another are two drawings
of it. A box the diagram states lists what it holds, and its listing outranks modelled containment where the two
disagree: a part listed in one box whose container is drawn in another stays in its box, and the relation is drawn
as a line. Where the container is drawn in the same box they agree, and the part was still taken out of its
container: the composition the editor had just made was drawn as a line between two elements on top of each other,
Check layout reported them as overlapping, and the container neither grew round the part nor took its label to the
top.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rendering._authored_grouping_members import (
    release_authored_members,
    resolve_authored_members,
    without_drawn_inside,
)
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test


def _record(artifact_id: str, alias: str) -> EntityRecord:
    return EntityRecord(
        artifact_id=artifact_id, artifact_type="application-component", name=alias, version="0.1.0",
        status="active", domain="application", subdomain="", path=Path(f"/fake/{artifact_id}.md"), keywords=(),
        extra={}, content_text="", display_blocks={}, display_label=alias, display_alias=alias, host_diagram_id=None,
    )


_WHOLE = _record("APP@1000000001.Whole1.whole", "APP_Whole1")
_PART = _record("APP@1000000002.Part22.part", "APP_Part22")
_ITS_PART = _record("APP@1000000003.Inner3.inner", "APP_Inner3")
_EVERYONE = [_WHOLE, _PART, _ITS_PART]


def _nesting() -> dict[str, list[EntityRecord]]:
    return {"APP_Whole1": [_PART], "APP_Part22": [_ITS_PART]}


def _released(groupings: list[dict[str, object]]) -> tuple[dict[str, list[EntityRecord]], set[str]]:
    children = _nesting()
    kept = release_authored_members(groupings, _EVERYONE, children, {"APP_Part22", "APP_Inner3"})
    return children, kept


def test_a_part_listed_in_its_container_s_box_stays_nested() -> None:
    children, kept = _released([{"label": "Box", "entity-ids": [_WHOLE.artifact_id, _PART.artifact_id]}])

    assert children["APP_Whole1"] == [_PART]
    assert kept == {"APP_Part22", "APP_Inner3"}


def test_a_part_listed_where_its_container_is_drawn_through_what_it_nests_in_stays_nested() -> None:
    """The inner part's container is unlisted, nested in a listed whole: it is drawn in that box all the same."""
    children, kept = _released([{"label": "Box", "entity-ids": [_WHOLE.artifact_id, _ITS_PART.artifact_id]}])

    assert children["APP_Part22"] == [_ITS_PART]
    assert "APP_Inner3" in kept


def test_a_part_listed_in_another_box_than_its_container_is_released_to_that_box() -> None:
    children, kept = _released([
        {"label": "Wholes", "entity-ids": [_WHOLE.artifact_id]}, {"label": "Parts", "entity-ids": [_PART.artifact_id]},
    ])

    assert children["APP_Whole1"] == []
    assert kept == {"APP_Inner3"}


def test_a_part_listed_in_a_box_inside_its_container_s_box_is_released_to_the_inner_box() -> None:
    children, _kept = _released([{
        "label": "Outer", "entity-ids": [_WHOLE.artifact_id],
        "groups": [{"label": "Inner", "entity-ids": [_PART.artifact_id]}],
    }])

    assert children["APP_Whole1"] == []


def test_a_box_does_not_draw_again_a_member_its_container_draws() -> None:
    resolved = resolve_authored_members(
        [{"label": "Box", "entity-ids": [_WHOLE.artifact_id, _PART.artifact_id]}], _EVERYONE,
    )

    [box] = without_drawn_inside(resolved, {"APP_Part22"})

    assert box.own_aliases() == ["APP_Whole1"]


@pytest.fixture
def client(rendered_model: RenderedModel) -> Iterator[TestClient]:
    repo = rendered_model.repo
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _preview(model: RenderedModel, client: TestClient, groupings: list[dict[str, object]]) -> dict[str, object]:
    process, check = model.ids["process"], model.ids["check"]
    artifact_id = Path(model.scenes["groupings"].path).stem
    answer = client.post(f"/api/diagrams/{artifact_id}/layout/geometry/preview", json={
        "diagram_type": "archimate-layered", "name": "A part in its container's box",
        "entity_ids": [process, check],
        "connection_ids": [f"{stable_id(process)}---{stable_id(check)}@@archimate-composition"],
        "authored_groupings": groupings,
    })
    assert answer.status_code == 200, answer.text
    picture: dict[str, object] = answer.json()
    return picture


def _keyed(picture: dict[str, object]) -> dict[str, dict[str, object]]:
    shapes = [*picture["elements"], *picture["boxes"]]  # type: ignore[misc]
    return {str(one["key"]): one for one in shapes if one.get("key")}


def _box_of(picture: dict[str, object], shape: dict[str, object]) -> object:
    """The label of the box *shape* is drawn in."""
    return {one["alias"]: one for one in picture["boxes"]}[shape["inside"]]["label"]  # type: ignore[attr-defined]


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_the_picture_draws_the_part_inside_its_container_with_no_line_for_the_relation(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    process, check = rendered_model.ids["process"], rendered_model.ids["check"]

    picture = _preview(rendered_model, client, [{"id": "g-box", "label": "Box", "entity-ids": [process, check]}])

    keyed = _keyed(picture)
    container = keyed[stable_id(process)]
    assert keyed[stable_id(check)]["inside"] == container["alias"], "the part is drawn inside its container"
    assert _box_of(picture, container) == "Box", "and the container inside the box that lists both"
    assert picture["relations"] == [], "the nesting is the relation's drawing: no line is drawn for it as well"


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_part_listed_in_another_box_stays_there_and_the_relation_is_a_line(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    process, check = rendered_model.ids["process"], rendered_model.ids["check"]

    picture = _preview(rendered_model, client, [
        {"id": "g-wholes", "label": "Wholes", "entity-ids": [process]},
        {"id": "g-parts", "label": "Parts", "entity-ids": [check]},
    ])

    keyed = _keyed(picture)
    assert _box_of(picture, keyed[stable_id(check)]) == "Parts"
    assert len(picture["relations"]) == 1  # type: ignore[arg-type]

