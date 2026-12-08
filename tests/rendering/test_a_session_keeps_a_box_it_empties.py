"""An editing session keeps a box it empties, and its save leaves the box out (owner, B200).

Taking the last element out of one of the diagram's own boxes does not take the box away while the session
lasts: the picture the session previews draws it, marked as holding nothing and addressed by its id, so the
author can put something into it again. The diagram the save writes never holds an empty box — the box goes,
with the layout that sized it, and the write says which.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import stable_id
from src.domain.diagrams.grouping_intents import Unnest, regrouped
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rendering.layout.empty_boxes import with_empty_boxes
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test

_BOXES = [
    {"id": "g-a", "label": "A", "entity-ids": ["APP@1.x"]}, {"id": "g-b", "label": "B", "entity-ids": ["APP@2.y"]},
]


def test_a_session_s_regrouping_keeps_the_box_it_empties_and_a_direct_one_drops_it() -> None:
    kept = regrouped(Unnest(("APP@1.x",)), _BOXES, diagram_id="", keeps_emptied=True)
    assert [one["id"] for one in kept.groupings] == ["g-a", "g-b"] and not kept.removed

    dropped = regrouped(Unnest(("APP@1.x",)), _BOXES, diagram_id="")
    assert [one["id"] for one in dropped.groupings] == ["g-b"] and dropped.removed == {"g-a"}


def _extent(left: float, top: float, right: float, bottom: float) -> dict[str, float]:
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def _picture() -> dict[str, object]:
    return {
        "canvas": _extent(0, 0, 400, 300),
        "elements": [{"alias": "e1", "extent": _extent(40, 60, 140, 110)}],
        "boxes": [{"alias": "GRPA_1", "key": "g-b", "extent": _extent(20, 20, 200, 200)}],
    }


def test_every_stated_box_the_picture_does_not_draw_is_drawn_below_it_marked_and_addressed_by_its_id() -> None:
    groupings = [*_BOXES, {"id": "g-c", "label": "C", "groups": [{"id": "g-d", "label": "D"}]}]

    drawn = with_empty_boxes(_picture(), groupings, None)

    boxes: list[dict[str, Any]] = drawn["boxes"]  # type: ignore[assignment]
    empty = [box for box in boxes if box.get("holds_nothing")]
    assert [(box["key"], box["label"]) for box in empty] == [("g-a", "A"), ("g-c", "C")], "a box in an empty one is its"
    assert all(box["kind"] == "authored-grouping" and box["section"] == "boxes" for box in empty)
    assert len({box["alias"] for box in boxes}) == len(boxes)
    tops = [box["extent"]["top"] for box in empty]
    assert all(top > 200 for top in tops), "below everything the picture draws"
    assert empty[0]["extent"]["right"] < empty[1]["extent"]["left"], "side by side, never on each other"
    canvas: dict[str, float] = drawn["canvas"]  # type: ignore[assignment]
    assert all(canvas["bottom"] > box["extent"]["bottom"] and canvas["right"] > box["extent"]["right"] for box in empty)


def test_an_empty_box_the_arrangement_places_is_drawn_where_it_puts_it() -> None:
    arrangement = {"boxes": {"g-a": {"x": 500, "y": 40, "w": 180, "h": 90}}}

    drawn = with_empty_boxes(_picture(), _BOXES, arrangement)

    [empty] = [box for box in drawn["boxes"] if box.get("holds_nothing")]  # type: ignore[attr-defined]
    assert empty["extent"] == _extent(500, 40, 680, 130)


def test_a_picture_that_draws_every_stated_box_is_left_as_it_is() -> None:
    picture = _picture()
    assert with_empty_boxes(picture, [_BOXES[1]], None) is picture


@pytest.fixture
def client(rendered_model: RenderedModel) -> Iterator[TestClient]:
    repo = rendered_model.repo
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_the_preview_draws_the_emptied_box_takes_an_element_back_into_it_and_the_save_leaves_it_out(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    path = Path(rendered_model.scenes["groupings"].path)
    artifact_id = path.stem
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    desk = detail["authored_groupings"][0]["groups"][0]
    [clerk] = desk["entity-ids"]
    body = {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"],
        "authored_groupings": detail["authored_groupings"],
    }
    out = [{"intent": "unnest", "keys": [clerk]}]
    url = f"/api/diagrams/{artifact_id}/layout/geometry/preview"

    emptied = client.post(url, json={**body, "grouping_intents": out})
    assert emptied.status_code == 200, emptied.text
    [empty] = [box for box in emptied.json()["boxes"] if box.get("holds_nothing")]
    assert (empty["key"], empty["label"]) == (desk["id"], "Desk")

    # On a picture arranged by hand the session carries the box's place, and the box is drawn there.
    arrangement = {
        "elements": {
            one["key"]: {"x": round(one["extent"]["left"]), "y": round(one["extent"]["top"])}
            for one in emptied.json()["elements"] if one.get("key")
        },
        "boxes": {desk["id"]: {"x": 900, "y": 40, "w": 200, "h": 100}},
    }
    arranged = client.post(url, json={**body, "grouping_intents": out, "arrangement": arrangement})
    assert arranged.status_code == 200, arranged.text
    [placed] = [box for box in arranged.json()["boxes"] if box.get("holds_nothing")]
    assert (placed["extent"]["left"], placed["extent"]["top"], placed["extent"]["right"]) == (900, 40, 1100)
    assert arranged.json()["layout"]["boxes"][desk["id"]] == arrangement["boxes"][desk["id"]], "its place is kept"

    back = [*out, {"intent": "nest", "keys": [clerk], "grouping": empty["key"]}]
    refilled = client.post(url, json={**body, "grouping_intents": back})
    assert refilled.status_code == 200, refilled.text
    picture = refilled.json()
    assert not [box for box in picture["boxes"] if box.get("holds_nothing")]
    [drawn] = [one for one in picture["elements"] if one.get("key") == stable_id(clerk)]
    assert {box["alias"]: box for box in picture["boxes"]}[drawn["inside"]]["key"] == desk["id"]

    saved = client.put(
        f"/api/diagrams/{artifact_id}", json={**body, "grouping_intents": out, "layout_patch": {}, "dry_run": False},
    )
    assert saved.status_code == 200, saved.text
    assert any("“Desk”" in warning for warning in saved.json()["warnings"])
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))["authored-groupings"]
    assert "Desk" not in str(stored)
