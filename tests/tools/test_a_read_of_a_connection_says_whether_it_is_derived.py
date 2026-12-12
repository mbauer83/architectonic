"""Every read that answers a stored connection says whether the ontology holds it directly or derives it.

One model, written here: two application components, one composing the other (a direct relationship)
and one serving the other (a derived relationship the ontology lets a model store). Each surface that
answers those connections is asked, and each must say `direct` of the first and `derived` of the
second in the one field `relationship_standing` — the connection catalogue's own verdict, so the
expectation is read from the catalogue rather than restated.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.stored_relationship_standing import stored_standing
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app

COMPOSITION, SERVING = "archimate-composition", "archimate-serving"


@pytest.fixture()
def model(tmp_path: Path) -> tuple[Path, str, str]:
    """The repository, the component both relationships start at, and the one they end at."""
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    whole, part = (
        str(mcp.artifact_create_entity(
            artifact_type="application-component", name=name, dry_run=False, repo_root=str(root)
        )["artifact_id"])
        for name in ("Whole", "Part")
    )
    for connection_type in (COMPOSITION, SERVING):
        written = mcp.artifact_add_connection(
            source_entity=whole, connection_type=connection_type, target_entity=part, dry_run=False,
            repo_root=str(root),
        )
        assert written["wrote"], written
    return root, whole, part


@pytest.fixture()
def served(model: tuple[Path, str, str]) -> TestClient:
    from src.infrastructure.rest.routers.connections.router import router as connections
    from src.infrastructure.rest.routers.entities.router import router as entities
    from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints

    root, _, _ = model
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    return TestClient(build_api_app(connections, entities, viewpoints))


def _tool(name: str):
    return mcp.mcp_read._tool_manager._tools[name].fn


def _by_type(rows: list[dict[str, object]], key: str = "conn_type") -> dict[object, object]:
    return {row[key]: row.get("relationship_standing") for row in rows}


EXPECTED = {COMPOSITION: "direct", SERVING: "derived"}
#: An ad-hoc viewpoint query that selects every element with the connections among them.
EVERY_CONNECTION = {"query_schema": 1, "connections": {"enabled": True}}


def test_the_fixture_is_what_the_catalogue_calls_direct_and_derived() -> None:
    standing = process_runtime_catalogs().connections.relationship_standing
    component = "application-component"
    assert standing(component, component, COMPOSITION).standing == "direct"
    assert standing(component, component, SERVING).derived


def test_rest_connection_list_states_the_standing(served: TestClient, model: tuple[Path, str, str]) -> None:
    _, whole, _ = model
    response = served.get("/api/connections", params={"entity_id": whole})
    assert response.status_code == 200, response.text
    assert _by_type(response.json()["items"]) == EXPECTED


def test_rest_connections_among_state_the_standing(served: TestClient, model: tuple[Path, str, str]) -> None:
    _, whole, part = model
    response = served.post("/api/connections/among", json={"entity_ids": [whole, part]})
    assert response.status_code == 200, response.text
    assert _by_type(response.json()["items"]) == EXPECTED


def test_rest_entity_context_states_the_standing_from_either_end(
    served: TestClient, model: tuple[Path, str, str],
) -> None:
    _, whole, part = model
    for entity_id, group in ((whole, "outbound"), (part, "inbound")):
        response = served.get(f"/api/entities/{entity_id}/context")
        assert response.status_code == 200, response.text
        assert _by_type(response.json()["connections"][group]) == EXPECTED


def test_rest_viewpoint_execution_states_the_standing_of_modelled_connections(
    served: TestClient, model: tuple[Path, str, str],
) -> None:
    response = served.post("/api/viewpoints/execute", json={"query": EVERY_CONNECTION})
    assert response.status_code == 200, response.text
    assert _by_type(response.json()["connections"], key="type") == EXPECTED


def test_mcp_find_connections_states_the_standing(model: tuple[Path, str, str]) -> None:
    root, whole, _ = model
    answer = _tool("artifact_query_find_connections_for")(
        whole, fields=["conn_type", "relationship_standing"], repo_root=str(root), repo_scope="engagement",
    )
    assert _by_type(answer["items"]) == EXPECTED


def test_mcp_read_artifact_states_the_standing_of_a_connection(model: tuple[Path, str, str]) -> None:
    root, whole, _ = model
    found = _tool("artifact_query_find_connections_for")(whole, repo_root=str(root), repo_scope="engagement")
    rows = [
        _tool("artifact_query_read_artifact")(
            {**found.get("every_row", {}), **row}["artifact_id"], repo_root=str(root), repo_scope="engagement",
        )
        for row in found["items"]
    ]
    assert _by_type(rows) == EXPECTED


def test_mcp_viewpoint_execution_states_the_standing(model: tuple[Path, str, str]) -> None:
    root, _, _ = model
    answer = _tool("artifact_query_viewpoint")(
        action="execute", query=EVERY_CONNECTION, fields=["type", "relationship_standing"],
        repo_root=str(root), repo_scope="engagement",
    )
    assert _by_type(answer["connections"], key="type") == EXPECTED


def test_a_relationship_the_ontology_classifies_as_neither_is_left_unmarked(model: tuple[Path, str, str]) -> None:
    root, whole, part = model
    repo = ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED)
    standing_of = process_runtime_catalogs().connections.relationship_standing
    assert stored_standing(standing_of, repo, whole, part, "no-such-relationship") is None
    assert stored_standing(standing_of, repo, whole, "no-such-element", SERVING) is None
