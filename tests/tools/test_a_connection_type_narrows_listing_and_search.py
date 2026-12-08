"""Connections use the same type filter in artifact lists and keyword searches."""

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.artifact_index.service import ArtifactIndex
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state
from src.infrastructure.rest.routers.connections.router import router
from tests.support.api_app import build_api_app

_TYPES = ("archimate-association", "archimate-influence")


@pytest.fixture()
def connected(tmp_path: Path) -> tuple[str, str, dict[str, str]]:
    root = tmp_path / "engagements" / "ENG-LINKS" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    repo_root = str(root)
    ids = [
        str(mcp.artifact_create_entity(
            artifact_type=kind, name=name, dry_run=False, repo_root=repo_root,
        )["artifact_id"])
        for kind, name in (("goal", "Availability"), ("requirement", "Recovery"))
    ]
    connections = {}
    for kind in _TYPES:
        result = mcp.artifact_add_connection(
            source_entity=ids[0], target_entity=ids[1], connection_type=kind,
            description="Asterimeter", dry_run=False, repo_root=repo_root,
        )
        assert result["wrote"], result
        connections[kind] = str(result["artifact_id"])
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    return repo_root, ids[0], connections


def _rest_ids(path: str, **filters: str | list[str]) -> set[str]:
    result = TestClient(build_api_app(router)).get(path, params=filters)
    assert result.status_code == 200, result.text
    return {row["artifact_id"] for row in result.json()["items"]}


def test_listing_agrees_with_rest_connection_type_filter(connected: tuple[str, str, dict[str, str]]) -> None:
    root, source, connections = connected
    tool = mcp.mcp_read._tool_manager._tools["artifact_query_list_artifacts"]  # noqa: SLF001 - registration

    for kind in (*_TYPES, "requirement"):
        listed = tool.fn(
            repo_root=root, repo_scope="engagement", artifact_type=kind, include_record_types=["connections"],
        )
        expected = {connections[kind]} if kind in connections else set()
        assert _rest_ids("/api/connections", entity_id=source, conn_type=kind) == expected
        assert {row["artifact_id"] for row in listed["items"]} == expected


@pytest.mark.parametrize("surface", ["REST", "MCP"])
@pytest.mark.parametrize("scored", [False, True], ids=["fts", "scored"])
def test_search_narrows_connections_by_their_type(
    connected: tuple[str, str, dict[str, str]], monkeypatch: pytest.MonkeyPatch, surface: str, scored: bool,
) -> None:
    root, _, connections = connected
    if scored:
        monkeypatch.setattr(ArtifactIndex, "search_fts", lambda *_args, **_kwargs: [])
    for types, expected in (
        ([_TYPES[1]], {connections[_TYPES[1]]}),
        (["requirement"], set()),
        (list(_TYPES), set(connections.values())),
    ):
        filters = {"artifact_type": types, "include_record_types": ["connections"]}
        if surface == "REST":
            found = _rest_ids("/api/search", q="Asterimeter", **filters)
        else:
            tool = mcp.mcp_read._tool_manager._tools["artifact_query_search_artifacts"]  # noqa: SLF001 - registration
            result = tool.fn(query="Asterimeter", repo_root=root, repo_scope="engagement", **filters)
            found = {row["artifact_id"] for row in result["items"]}
        assert found == expected
