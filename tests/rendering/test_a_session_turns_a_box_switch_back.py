"""A box switch unchecked and checked again in one editing session gives the boxes back (B200 4.3).

The session adopts the boxes a preview wrote down when its switch was unchecked. Its next preview states the
options those boxes were written under, so checking the switch again turns from *own* and the server replaces
the own boxes with computed ones. Turned from the stored diagram's options instead — still *automatic* — nothing
would be turned, and the diagram would keep its own boxes under a switch that says automatic.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test


@pytest.fixture
def client(rendered_model: RenderedModel) -> Iterator[TestClient]:
    repo = rendered_model.repo
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _kinds(picture: dict[str, object]) -> list[str]:
    boxes = picture["boxes"]
    assert isinstance(boxes, list)
    return sorted(box["kind"] for box in boxes)


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_switch_checked_again_turns_from_the_options_the_session_s_boxes_were_written_under(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    artifact_id = Path(rendered_model.scenes["type-boxes"].path).stem
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    body = {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"],
    }
    url = f"/api/diagrams/{artifact_id}/layout/geometry/preview"
    stored = client.post(url, json=body).json()
    assert "domain" in _kinds(stored), "the scene draws computed layer boxes"

    own = {"layer_boxes": "own"}
    unchecked = client.post(url, json={**body, "rendering_options": own})
    assert unchecked.status_code == 200, unchecked.text
    written = unchecked.json()
    assert written["boxes_written_down"] and "domain" not in _kinds(written)

    session = {**body, "authored_groupings": written["authored_groupings"]}
    automatic = {"layer_boxes": "automatic"}
    checked = client.post(url, json={**session, "rendering_options": automatic, "switches_from": own})
    assert checked.status_code == 200, checked.text
    again = checked.json()
    assert again["boxes_replaced"], "the own layer boxes are given back"
    assert _kinds(again) == _kinds(stored)
    assert not any("domain" in (one.get("rule") or {}) for one in again["authored_groupings"])

    # While the switch stays off, a further preview of the session writes nothing down again.
    kept = client.post(url, json={**session, "rendering_options": own, "switches_from": own}).json()
    assert "boxes_written_down" not in kept and _kinds(kept) == _kinds(written)


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_box_deleted_after_its_switch_was_unchecked_in_the_session_is_not_written_down_again_by_the_save(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    """The save turns from the options the session's boxes were written under, as its preview does. Turned from
    the stored ones, the layer the deleted box drew would be computed again and written back."""
    path = Path(rendered_model.scenes["type-boxes"].path)
    artifact_id = path.stem
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    body = {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"],
    }
    own = {"layer_boxes": "own"}
    written = client.post(
        f"/api/diagrams/{artifact_id}/layout/geometry/preview", json={**body, "rendering_options": own},
    ).json()["authored_groupings"]
    assert len(written) > 1, "the scene draws more than one layer box"
    kept = written[1:]

    saved = client.put(f"/api/diagrams/{artifact_id}", json={
        **body, "authored_groupings": kept, "rendering_options": own, "switches_from": own, "layout_patch": {},
        "dry_run": False,
    })
    assert saved.status_code == 200, saved.text

    stored = client.get(f"/api/diagrams/{artifact_id}").json()
    assert [one["label"] for one in stored["authored_groupings"]] == [one["label"] for one in kept]
    assert stored["rendering_options"]["layer_boxes"] == "own"
    drawn = client.get(f"/api/diagrams/{artifact_id}/layout/geometry").json()
    assert "domain" not in _kinds(drawn), "no layer box is computed for the layer whose box was deleted"


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_the_boxes_a_preview_writes_down_are_addressed_by_the_ids_it_answers(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    """Identified as the save identifies them. Answered without ids, no drawn box carries its grouping's key, and
    a box that does hold something is then taken for one that holds nothing."""
    artifact_id = Path(rendered_model.scenes["type-boxes"].path).stem
    detail = client.get(f"/api/diagrams/{artifact_id}").json()
    body = {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"],
    }
    picture = client.post(
        f"/api/diagrams/{artifact_id}/layout/geometry/preview",
        json={**body, "rendering_options": {"layer_boxes": "own"}},
    ).json()

    ids = {one.get("id") for one in picture["authored_groupings"]}
    assert None not in ids
    own = [box for box in picture["boxes"] if box["kind"] == "authored-grouping"]
    assert own, "the layer boxes are drawn as the diagram's own"
    assert {box.get("key") for box in own} <= ids
    assert not [box for box in picture["boxes"] if box.get("holds_nothing")]
