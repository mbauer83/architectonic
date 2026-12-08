"""B201 over REST — `DELETE /api/connections/{id}` takes the relation out of every diagram that draws it.

The same deletion as `artifact_edit_connection(operation='remove')`, answered over HTTP: a dry run (200)
names the diagrams it would redraw, a committed deletion that redrew any answers them (200), and a
hand-laid drawing refuses it (400), named, with nothing written. On a copy of the self-model, subjects
chosen by shape.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from tests.support.api_app import build_api_app
from tests.support.authoring_flows import Flow, tree_digest
from tests.support.drawn_relations import drawn_by, hand_laid, relation_drawn


@pytest.fixture
def flow(self_model: Path) -> Flow:
    return Flow.over(self_model)


@pytest.fixture
def client(flow: Flow) -> TestClient:
    gui_state.init_state(ArtifactRepository(shared_artifact_index([flow.repo]), scope=UNRESTRICTED), flow.repo, None)
    app = build_api_app(connections_router)
    catalogs = build_runtime_catalogs(get_module_registry())
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: catalogs
    return TestClient(app)


class TestOverRest:
    def test_a_dry_run_answers_the_diagrams_it_would_redraw(self, flow: Flow, client: TestClient) -> None:
        relation = relation_drawn(flow.store(), by_hand_laid=False)
        before = tree_digest(flow.repo)

        answered = client.delete(f"/api/connections/{relation.artifact_id}?dry_run=true")

        assert answered.status_code == 200, answered.text
        drawing = {d.artifact_id for d in drawn_by(flow.store(), relation)}
        assert {d["artifact_id"] for d in answered.json()["redrawn_diagrams"]} == drawing
        assert tree_digest(flow.repo) == before

    def test_a_deletion_answers_the_diagrams_it_redrew(self, flow: Flow, client: TestClient) -> None:
        relation = relation_drawn(flow.store(), by_hand_laid=False)
        drawing = {d.artifact_id for d in drawn_by(flow.store(), relation)}

        answered = client.delete(f"/api/connections/{relation.artifact_id}?dry_run=false")
        flow.check(f"deleting {relation.artifact_id} over REST")

        assert answered.status_code == 200, answered.text
        assert {d["artifact_id"] for d in answered.json()["redrawn_diagrams"]} == drawing
        assert flow.store().diagrams_referencing_artifact(relation.artifact_id) == []

    def test_a_hand_laid_drawing_refuses_it_naming_the_diagram(self, flow: Flow, client: TestClient) -> None:
        relation = relation_drawn(flow.store(), by_hand_laid=True)
        pinned = [d.artifact_id for d in drawn_by(flow.store(), relation) if hand_laid(d)]
        before = tree_digest(flow.repo)

        answered = client.delete(f"/api/connections/{relation.artifact_id}?dry_run=false")

        assert answered.status_code == 400, answered.text
        assert all(d in answered.text for d in pinned)
        assert tree_digest(flow.repo) == before
