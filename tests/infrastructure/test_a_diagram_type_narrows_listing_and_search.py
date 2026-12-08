"""A diagram's type, named as `artifact_type`, narrows the diagrams the listing and keyword search answer with.

Every diagram's `artifact_type` is `diagram`, and the one predicate both reads share compared the named type
with it, so `artifact_type="c4-container"` found no diagram at all. The predicate now reads the diagram's own
type, `diagram_type`; `diagram` still names every diagram.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from tests.support.api_app import build_api_app

WORD = "Bladderwrack"
CONTAINERS = "DIA@1000000931.Bladd.bladderwrack-containers"
SEQUENCE = "DIA@1000000932.Bladd.bladderwrack-sequence"
NAMES = {CONTAINERS: f"{WORD} containers", SEQUENCE: f"{WORD} sequence"}


def _diagram(root: Path, artifact_id: str, diagram_type: str) -> None:
    path = root / "diagram-catalog" / "diagrams" / f"{artifact_id}.puml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nartifact-id: {artifact_id}\nartifact-type: diagram\ndiagram-type: {diagram_type}\n"
        f"name: {NAMES[artifact_id]}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n"
        "@startuml\n@enduml\n",
        encoding="utf-8",
    )


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("diagram-type") / "engagements" / "ENG-BLADD" / "architecture-repository"
    _diagram(root, CONTAINERS, "c4-container")
    _diagram(root, SEQUENCE, "sequence")
    return root


def _repository(root: Path) -> ArtifactRepository:
    return ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED)


def _mcp_read(name: str) -> Any:
    return mcp_artifact_server.mcp_read._tool_manager._tools[name].fn  # noqa: SLF001


def _searched(root: Path, surface: str, artifact_type: str) -> set[str]:
    filters = {"include_record_types": ["diagrams"], "artifact_type": artifact_type}
    if surface == "REST":
        gui_state.init_state(_repository(root), root, None)
        response = TestClient(build_api_app(connections_router)).get("/api/search", params={"q": WORD, **filters})
        assert response.status_code == 200, response.text
        answer = response.json()
    else:
        answer = _mcp_read("artifact_query_search_artifacts")(
            WORD, repo_root=str(root), repo_scope="engagement", **filters,
        )
    return {row["name"] for row in answer["items"]}


def _listed(root: Path, artifact_type: str | list[str]) -> set[str]:
    answer = _mcp_read("artifact_query_list_artifacts")(
        repo_root=str(root), repo_scope="engagement", include_record_types=["diagrams"], artifact_type=artifact_type,
    )
    return {row["name"] for row in answer["items"]}


CASES = [
    ("c4-container", {NAMES[CONTAINERS]}),
    ("sequence", {NAMES[SEQUENCE]}),
    ("diagram", set(NAMES.values())),
    ("c4-component", set()),
    ("requirement", set()),
]


@pytest.mark.parametrize(("artifact_type", "expected"), CASES)
@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_search_finds_the_diagrams_of_the_named_type(
    root: Path, surface: str, artifact_type: str, expected: set[str],
) -> None:
    assert _searched(root, surface, artifact_type) == expected


@pytest.mark.parametrize(("artifact_type", "expected"), CASES)
def test_the_listing_lists_the_diagrams_of_the_named_type(root: Path, artifact_type: str, expected: set[str]) -> None:
    assert _listed(root, artifact_type) == expected


def test_a_list_of_types_lists_the_diagrams_of_each(root: Path) -> None:
    assert _listed(root, ["c4-container", "sequence"]) == set(NAMES.values())
