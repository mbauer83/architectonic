"""Artifact answers never publish the server location of a fixture repository."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.mcp.artifact_mcp.verify_tools import artifact_verify
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import documents, state
from src.infrastructure.rest.routers.diagrams.router import router as diagrams
from src.infrastructure.rest.routers.entities.router import router as entities
from src.infrastructure.rest.routers.entities.search import router as search
from tests.support.api_app import build_api_app

_ENTITY = "REQ@1712870400.Paths1.requirement"
_DOCUMENT = "ADR@1712870400.Paths2.decision"
_DIAGRAM = "DIA@1712870400.Paths3.overview"
_ENTITY_PATH = f"model/motivation/requirement/{_ENTITY}.md"
_DOCUMENT_PATH = f"docs/adr/review/{_DOCUMENT}.md"
_DIAGRAM_PATH = f"diagram-catalog/diagrams/{_DIAGRAM}.puml"


def _write(root: Path, relative: str, frontmatter: str, body: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter}status: draft\nversion: 0.1.0\n---\n\n{body}\n", encoding="utf-8")


@pytest.fixture
def artifact_roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    engagement = tmp_path / "engagement"
    enterprise = tmp_path / "enterprise"
    _write(engagement, _ENTITY_PATH,
           f"artifact-id: {_ENTITY}\nartifact-type: requirement\nname: Fixture Requirement\n", "Fixture entity.")
    _write(engagement, _DOCUMENT_PATH,
           f"artifact-id: {_DOCUMENT}\nartifact-type: document\ndoc-type: adr\ntitle: Fixture Decision\n",
           f"## Decision\n\nSee [the requirement](../../../{_ENTITY_PATH}).")
    _write(enterprise, _DIAGRAM_PATH,
           f"artifact-id: {_DIAGRAM}\nartifact-type: diagram\ndiagram-type: archimate\nname: Fixture Overview\n",
           "@startuml\ntitle Fixture Overview\n@enduml")
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    return engagement, enterprise


def _check_json(answer: object, tmp_path: Path) -> None:
    assert str(tmp_path) not in json.dumps(answer)


def test_rest_artifact_answers(tmp_path: Path, artifact_roots: tuple[Path, Path]) -> None:
    engagement, enterprise = artifact_roots
    repo = ArtifactRepository(combined_artifact_index(engagement, enterprise), scope=UNRESTRICTED)
    state.init_state(repo, engagement, enterprise)
    client = TestClient(build_api_app(entities, documents.router, diagrams, search))

    def get(url: str) -> dict:
        response = client.get(url)
        assert response.status_code == 200, response.text
        answer = response.json()
        _check_json(answer, tmp_path)
        return answer

    assert get("/api/entities")["items"]
    assert get("/api/artifact-search?q=Fixture")["items"]
    hits = get("/api/reference-search?q=Fixture")["items"]
    assert {row["path"] for row in hits} == {_ENTITY_PATH, _DOCUMENT_PATH, _DIAGRAM_PATH}
    entity = get(f"/api/entities/{_ENTITY}")
    assert entity["path"] == _ENTITY_PATH
    assert entity["referenced_in_documents"][0]["path"] == _DOCUMENT_PATH
    assert get(f"/api/entities/{_ENTITY}/context")["entity"]["path"] == _ENTITY_PATH
    assert get(f"/api/documents/{_DOCUMENT}")["path"] == _DOCUMENT_PATH
    assert get(f"/api/diagrams/{_DIAGRAM}")["path"] == _DIAGRAM_PATH


def test_mcp_artifact_answers(tmp_path: Path, artifact_roots: tuple[Path, Path]) -> None:
    engagement, _enterprise = artifact_roots
    tools = mcp_read._tool_manager._tools
    arguments = {"repo_root": str(engagement), "repo_scope": "both"}
    listed = tools["artifact_query_list_artifacts"].fn(**arguments)
    searched = tools["artifact_query_search_artifacts"].fn("Fixture", **arguments)
    for answer in (listed, searched):
        assert answer["items"]
        _check_json(answer, tmp_path)
    stats = tools["artifact_query_stats"].fn(**arguments)
    neighbors = tools["artifact_query_find_neighbors"].fn(_ENTITY, **arguments)
    assert stats["entities"] == 1
    assert neighbors["entity_id"] == _ENTITY
    _check_json(stats, tmp_path)
    _check_json(neighbors, tmp_path)

    for artifact_id, relative_path in (
        (_ENTITY, _ENTITY_PATH), (_DOCUMENT, _DOCUMENT_PATH), (_DIAGRAM, _DIAGRAM_PATH),
    ):
        detail = tools["artifact_query_read_artifact"].fn(artifact_id, detail="full", **arguments)
        _check_json(detail, tmp_path)
        assert detail["path"] == relative_path
        if artifact_id == _ENTITY:
            assert detail["referenced_in_documents"][0]["path"] == _DOCUMENT_PATH

    result = asyncio.run(artifact_verify(_ENTITY_PATH, repo_root=str(engagement), repo_scope="both"))
    _check_json(result, tmp_path)
    assert result["path"] == _ENTITY_PATH
    assert result["issues"]
    assert all(issue["location"] == _ENTITY_PATH for issue in result["issues"])

    report = asyncio.run(artifact_verify(
        repo_root=str(engagement), repo_scope="both", confirm_full_pass=True, include_diagrams=False,
    ))
    _check_json(report, tmp_path)
    assert any(item["path"] == _ENTITY_PATH for item in report["items"])
