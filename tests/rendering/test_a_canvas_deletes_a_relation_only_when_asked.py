"""On a canvas, removing a line removes only the drawing; deleting the relation from the model is a command.

B201, the owner's rule of 2026-12-08: taking a line off a diagram is the diagram's composition and leaves
the relation in the model and on every other diagram. `model.relation.delete`, a save's command, deletes
it from the model in the save's write through the one deletion (`delete_connection_from_the_model`), which
takes it out of every other diagram that draws it; the elements stay drawn.

Over the pictures the product renders (`tests.support.rendered_pictures`), through the save the canvas
makes (`PUT /api/diagrams/{id}`).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import stable_conn_id, stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

SCENE = "top-to-bottom"


@pytest.fixture
def client(rendered_model: RenderedModel) -> Iterator[TestClient]:
    s.init_state(
        ArtifactRepository(shared_artifact_index([rendered_model.repo]), scope=UNRESTRICTED),
        rendered_model.repo, None,
    )
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _drawn_here_and_elsewhere(model: RenderedModel, client: TestClient) -> tuple[str, str, set[str]]:
    """This scene's diagram, a relation it draws that another diagram draws too, and those others."""
    here = Path(model.scenes[SCENE].path).stem
    detail = client.get(f"/api/diagrams/{here}").json()
    # From the last: the picture without the first relation crashes GraphViz 2.43 (an error image), which a
    # save carrying model commands refuses. That is the renderer's, and the same on any command.
    for relation in reversed(detail["connection_ids_used"]):
        others = {d.artifact_id for d in s.get_repo().diagrams_referencing_artifact(relation)} - {here}
        if others:
            return here, relation, others
    pytest.fail("the rendered model draws no relation on two diagrams")


def _saved_without(client: TestClient, diagram: str, relation: str, **more: Any) -> dict[str, Any]:
    detail = client.get(f"/api/diagrams/{diagram}").json()
    return {
        "diagram_type": detail["diagram_type"], "name": detail["name"], "entity_ids": detail["entity_ids_used"],
        "connection_ids": [one for one in detail["connection_ids_used"]
                           if stable_conn_id(one) != stable_conn_id(relation)],
        "dry_run": False, **more,
    }


def _drawing(relation: str) -> set[str]:
    return {d.artifact_id for d in s.get_repo().diagrams_referencing_artifact(relation)}


def test_removing_the_line_leaves_the_relation_in_the_model_and_on_other_diagrams(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    here, relation, others = _drawn_here_and_elsewhere(rendered_model, client)

    answer = client.put(f"/api/diagrams/{here}", json=_saved_without(client, here, relation))

    assert answer.status_code == 200, answer.text
    assert s.get_repo().get_connection(relation) is not None
    assert _drawing(relation) == others


def test_deleting_the_relation_takes_it_out_of_the_model_and_every_diagram(
    rendered_model: RenderedModel, client: TestClient,
) -> None:
    # The sideways scene was turned by hand, unmarked: a re-sync keeps it as drawn, so a relation it draws is
    # not deleted from under it (`test_a_sync_keeps_a_body_drawn_by_hand`). Without it, every drawing is
    # generated.
    sideways = Path(rendered_model.scenes["left-to-right"].path).stem
    assert client.delete(f"/api/diagrams/{sideways}?dry_run=false").status_code in (200, 204)
    here, relation, others = _drawn_here_and_elsewhere(rendered_model, client)
    ends = {stable_id(end) for end in relation.split("@@")[0].split("---")}
    body = _saved_without(client, here, relation, commands=[{"op": "model.relation.delete", "artifact_id": relation}])

    previewed = client.put(f"/api/diagrams/{here}", json={**body, "dry_run": True})
    assert previewed.status_code == 200, previewed.text
    assert s.get_repo().get_connection(relation) is not None
    assert _drawing(relation) == {here, *others}

    answer = client.put(f"/api/diagrams/{here}", json=body)

    assert answer.status_code == 200, answer.text
    assert s.get_repo().get_connection(relation) is None
    assert _drawing(relation) == set()
    for other in others:
        drawn = {stable_id(one) for one in client.get(f"/api/diagrams/{other}").json()["entity_ids_used"]}
        assert ends <= drawn, other
