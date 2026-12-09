"""Entity reads identify the repository that holds each record."""

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app
from tests.support.search_visibility_fixtures import ENTERPRISE_REQ_ID, REQ_ID, entity_md, write_file

_EXPECTED = {REQ_ID: False, ENTERPRISE_REQ_ID: True}


@pytest.fixture()
def mounted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, str]:
    engagement = tmp_path / "a-project"
    enterprise = tmp_path / "z-shared-model"
    for root, artifact_id in ((engagement, REQ_ID), (enterprise, ENTERPRISE_REQ_ID)):
        name = f"Ownership Guidelines {root.name}"
        write_file(
            root / "model" / "motivation" / "requirement" / f"{artifact_id}.md",
            entity_md(artifact_id, "requirement", name),
        )
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    index = combined_artifact_index(engagement, enterprise)
    index.refresh()
    state.init_state(ArtifactRepository(index, scope=UNRESTRICTED), engagement, enterprise)
    return TestClient(build_api_app(entities_router, connections_router)), str(engagement)


def _rest(client: TestClient, path: str) -> dict:
    response = client.get(path)
    assert response.status_code == 200, response.text
    return response.json()


def test_mixed_mount_ownership_on_detail_list_and_search(mounted: tuple[TestClient, str]) -> None:
    client, root = mounted
    tools = mcp.mcp_read._tool_manager._tools  # noqa: SLF001 - exercise registered tools
    read = tools["artifact_query_read_artifact"].fn
    listed = tools["artifact_query_list_artifacts"].fn(repo_root=root)
    searched = tools["artifact_query_search_artifacts"].fn(
        query="Ownership Guidelines", repo_root=root, include_record_types=["entities"],
    )
    detail = {aid: read(artifact_id=aid, repo_root=root) for aid in _EXPECTED}
    assert all(result["repo_scope"] == "both" for result in detail.values())

    rest_ownership = {
        "detail": {aid: _rest(client, f"/api/entities/{aid}")["is_global"] for aid in _EXPECTED},
        "list": {row["artifact_id"]: row["is_global"] for row in _rest(client, "/api/entities")["items"]},
        "search": {
            row["artifact_id"]: row["is_global"]
            for row in _rest(client, "/api/search?q=Ownership+Guidelines&include_record_types=entities")["items"]
        },
    }
    assert rest_ownership == dict.fromkeys(("detail", "list", "search"), _EXPECTED)
    assert {
        "detail": {aid: result.get("is_global") for aid, result in detail.items()},
        "list": {row["artifact_id"]: row.get("is_global") for row in listed["items"]},
        "search": {row["artifact_id"]: row.get("is_global") for row in searched["items"]},
    } == rest_ownership


@pytest.mark.parametrize("tool_name", ["list", "search"])
def test_explicit_ownership_field_stays_on_each_row(mounted: tuple[TestClient, str], tool_name: str) -> None:
    _, root = mounted
    tools = mcp.mcp_read._tool_manager._tools  # noqa: SLF001 - exercise registered tools
    kwargs = {"query": "Ownership Guidelines", "include_record_types": ["entities"]} if tool_name == "search" else {}
    result = tools[f"artifact_query_{tool_name}_artifacts"].fn(
        repo_root=root, repo_scope="enterprise", fields=["artifact_id", "is_global"], **kwargs,
    )
    assert result["items"] == [{"artifact_id": ENTERPRISE_REQ_ID, "is_global": True}]
