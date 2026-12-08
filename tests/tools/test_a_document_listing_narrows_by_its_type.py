"""A document listing narrows by type: the MCP artifact listing and the REST document listing agree.

`artifact_query_list_artifacts(artifact_type="standard", include_record_types=["documents"])` listed every
document, decisions included, because the index's listing narrowed entities and diagrams by type and
documents by status only. The REST document listing narrowed by type all along, so the two surfaces
answered one question differently. Both now read one predicate, and keyword search reads it too.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.repo_default_schemata import BASE_DOCUMENT_SCHEMAS
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-DOCS" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    documents = root / ".arch-repo" / "documents"
    documents.mkdir(parents=True)
    for doc_type in ("adr", "standard"):
        (documents / f"{doc_type}.json").write_text(json.dumps(BASE_DOCUMENT_SCHEMAS[doc_type]), encoding="utf-8")
    requirement = mcp.artifact_create_entity(
        artifact_type="requirement", name="Traceable Failures", dry_run=False, repo_root=str(root)
    )["artifact_id"]
    for doc_type, title, body in (
        ("adr", "Retry With Backoff", "## Context\n\nc\n\n## Decision\n\nd\n\n## Consequences\n\nc\n"),
        ("standard", "Coding Guidelines",
         f"## Scope\n\ns\n\n## Motivation\n\nm\n\n## Summary\n\ns\n\n## Specification\n\n[Why]({requirement}).\n"),
    ):
        written = mcp.artifact_create_document(
            doc_type=doc_type, title=title, status="accepted", dry_run=False, repo_root=str(root),
            extra_frontmatter={"applies_to": ["code"]} if doc_type == "standard" else None,
            body=body.replace("\n\n", "\n\nAsterimeter. ", 1),
        )
        assert written["wrote"], written
    return root


def _through_mcp(repo_root: Path, **params: object) -> set[str]:
    tool = mcp.mcp_read._tool_manager._tools["artifact_query_list_artifacts"]  # noqa: SLF001 - the registration
    listed = tool.fn(repo_root=str(repo_root), repo_scope="engagement", **params)
    return {str(row["name"]) for row in listed["items"]}


def _over_rest(repo_root: Path, **params: str) -> set[str]:
    from starlette.testclient import TestClient

    from src.infrastructure.app_bootstrap import install_module_registry
    from src.infrastructure.rest.routers.documents import router

    gui_state.init_state(ArtifactRepository(shared_artifact_index([repo_root]), scope=UNRESTRICTED), repo_root, None)
    app = build_api_app(router)
    install_module_registry(app)
    response = TestClient(app).get("/api/documents", params=params)
    assert response.status_code == 200, response.text
    return {str(row["title"]) for row in response.json()["items"]}


def test_a_document_type_narrows_the_artifact_listing(repo_root: Path) -> None:
    assert _through_mcp(repo_root, artifact_type="standard", include_record_types=["documents"]) == {
        "Coding Guidelines"
    }


def test_both_surfaces_answer_the_same_documents_for_a_type(repo_root: Path) -> None:
    for doc_type in ("adr", "standard"):
        assert _through_mcp(repo_root, artifact_type=doc_type, include_record_types=["documents"]) == _over_rest(
            repo_root, doc_type=doc_type
        )


def test_without_a_type_every_document_is_listed(repo_root: Path) -> None:
    assert _through_mcp(repo_root, include_record_types=["documents"]) == {"Retry With Backoff", "Coding Guidelines"}


def test_a_type_of_another_kind_lists_no_document(repo_root: Path) -> None:
    """As an entity type narrows diagrams to none, it narrows documents to none: one meaning per filter."""
    assert _through_mcp(repo_root, artifact_type="requirement", include_record_types=["documents"]) == set()


@pytest.mark.parametrize(("artifact_type", "found"), [
    ("standard", {"Coding Guidelines"}),
    ("adr", {"Retry With Backoff"}),
    ("requirement", set()),
])
@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_a_type_narrows_the_documents_keyword_search_finds(
    repo_root: Path, surface: str, artifact_type: str, found: set[str],
) -> None:
    """Search reads the listing's predicate: a document's type narrows it, a type of another kind leaves none."""
    from starlette.testclient import TestClient

    from src.infrastructure.rest.routers.connections.router import router

    filters = {"artifact_type": artifact_type, "include_record_types": ["documents"]}
    if surface == "REST":
        repo = ArtifactRepository(shared_artifact_index([repo_root]), scope=UNRESTRICTED)
        gui_state.init_state(repo, repo_root, None)
        response = TestClient(build_api_app(router)).get("/api/search", params={"q": "Asterimeter", **filters})
        assert response.status_code == 200, response.text
        answer = response.json()
    else:
        tool = mcp.mcp_read._tool_manager._tools["artifact_query_search_artifacts"]  # noqa: SLF001 - registration
        answer = tool.fn(query="Asterimeter", repo_root=str(repo_root), repo_scope="engagement", **filters)
    assert {row["name"] for row in answer["items"]} == found
