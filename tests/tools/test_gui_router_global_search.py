"""Tests for the GUI global-search endpoint (GET /api/search, connections router).

Regression coverage for two defects in the navigation search dropdown:
- Documents were mislabeled (artifact_type fell back to "connection") and had an empty
  name because the serializer read ``name`` instead of ``title``.
- Connections (relationships, not navigable destinations) appeared as dead results.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.app_bootstrap import install_module_registry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from tests.support.api_app import build_api_app

pytest.importorskip("httpx")

DOC_ID = "STD@1000000050.GblDoc.coding-conventions"
SRC_ID = "REQ@1000000050.GblSrc.alpha-requirement"
TGT_ID = "REQ@1000000050.GblTgt.beta-requirement"
_CONN_TOKEN = "zephyrlink"
DIAGRAM_ID = "ACT@1000000050.GblAct.alpha-workflow"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _entity_md(artifact_id: str, name: str) -> str:
    slug = artifact_id.split(".")[-1].replace("-", "_")
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: requirement
name: "{name}"
version: 0.1.0
status: active
last-updated: '2026-01-01'
---

<!-- §content -->

## {name}

Test entity.

## Properties

| Attribute | Value |
|---|---|
| (none) | (none) |

<!-- §display -->

### archimate

```yaml
domain: Motivation
element-type: Requirement
label: "{name}"
alias: REQ_{slug}
```
"""


def _connection_md() -> str:
    return f"""\
---
source-entity: {SRC_ID}
version: 0.1.0
status: draft
last-updated: '2026-01-01'
---

<!-- §connections -->

### archimate-association → {TGT_ID}

This {_CONN_TOKEN} relationship couples alpha to beta.
"""


def _doc_md() -> str:
    return f"""\
---
artifact-id: {DOC_ID}
artifact-type: document
doc-type: standard
title: "Coding Conventions"
version: 0.1.0
status: draft
last-updated: '2026-01-01'
---

# Coding Conventions

These conventions cover {_CONN_TOKEN} naming and style.
"""


def _activity_diagram() -> str:
    return f"""\
---
artifact-id: {DIAGRAM_ID}
artifact-type: diagram
name: "Alpha Workflow"
diagram-type: activity
version: 0.1.0
status: draft
last-updated: '2026-01-01'
diagram-entities:
  action:
    - id: alpha
      label: Alpha Requirement
---
@startuml alpha-workflow
@enduml
"""


@pytest.fixture()
def search_client(tmp_path: Path):
    from starlette.testclient import TestClient

    root = tmp_path / "engagements" / "ENG-GBL" / "architecture-repository"
    _write(root / "model" / "motivation" / "requirement" / f"{SRC_ID}.md", _entity_md(SRC_ID, "Alpha Requirement"))
    _write(root / "model" / "motivation" / "requirement" / f"{TGT_ID}.md", _entity_md(TGT_ID, "Beta Requirement"))
    _write(root / "model" / "motivation" / "requirement" / f"{SRC_ID}.outgoing.md", _connection_md())
    _write(root / "docs" / "standard" / f"{DOC_ID}.md", _doc_md())
    _write(root / "diagram-catalog" / "diagrams" / f"{DIAGRAM_ID}.puml", _activity_diagram())

    repo = ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED)
    gui_state.init_state(repo, root, None)
    app = build_api_app(connections_router)
    install_module_registry(app)
    return TestClient(app), repo


class TestGlobalSearchDocumentFields:
    def test_document_hit_uses_title_not_empty_name(self, search_client) -> None:
        client, _ = search_client
        hits = client.get("/api/search?q=conventions").json()["items"]
        doc = next(h for h in hits if h["artifact_id"] == DOC_ID)
        assert doc["record_type"] == "document"
        assert doc["name"] == "Coding Conventions"

    def test_document_hit_type_is_doc_type_not_connection(self, search_client) -> None:
        client, _ = search_client
        hits = client.get("/api/search?q=conventions").json()["items"]
        doc = next(h for h in hits if h["artifact_id"] == DOC_ID)
        assert doc["artifact_type"] == "standard"


class TestGlobalSearchExcludesConnections:
    def test_no_connection_record_types_returned(self, search_client) -> None:
        client, _ = search_client
        hits = client.get(f"/api/search?q={_CONN_TOKEN}").json()["items"]
        assert hits, "query should match the document/connection content"
        assert all(h["record_type"] != "connection" for h in hits)

    def test_connection_would_match_when_included(self, search_client) -> None:
        """Sanity check: the connection IS indexed and matchable — exclusion is deliberate."""
        _, repo = search_client
        result = repo.search_artifacts(_CONN_TOKEN, limit=20, include_connections=True)
        assert any(h.record_type == "connection" for h in result.hits)


class TestGlobalSearchEntityPriority:
    def test_diagram_owned_match_does_not_displace_model_entity(self, search_client) -> None:
        client, _ = search_client
        hits = client.get("/api/search?q=Alpha%20Requirement").json()["items"]
        assert hits[0]["artifact_id"] == SRC_ID
        assert not any("#action/" in hit["artifact_id"] for hit in hits)


class TestGlobalSearchPagesByRank:
    def test_walking_one_hit_at_a_time_visits_what_one_page_holds(self, search_client) -> None:
        client, _ = search_client
        whole = [hit["artifact_id"] for hit in client.get("/api/search?q=Requirement&limit=50").json()["items"]]

        walked: list[str] = []
        cursor: str | None = None
        for _ in range(len(whole) + 1):
            asked = {"q": "Requirement", "limit": 1, **({"cursor": cursor} if cursor else {})}
            page = client.get("/api/search", params=asked).json()
            walked.extend(hit["artifact_id"] for hit in page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break

        assert len(whole) > 1
        assert walked == whole

    def test_a_hit_names_no_file(self, search_client) -> None:
        client, _ = search_client
        hits = client.get("/api/search?q=Requirement").json()["items"]

        assert hits and all("path" not in hit for hit in hits)


@pytest.mark.parametrize(("query", "filters", "expected_kind"), [
    (_CONN_TOKEN, {"include_record_types": ["connections"]}, "connection"),
    ("Alpha", {"include_record_types": ["entities"], "domain": ["MOTIVATION", "Business"]}, "entity"),
    ("Alpha", {"include_record_types": ["entities"], "artifact_type": ["requirement", "goal"]}, "entity"),
    (_CONN_TOKEN, {
        "include_record_types": ["documents", "connections"],
        "prefer_record_type": "document", "strict_record_type": True,
    }, "document"),
])
def test_search_filters_select_the_same_hits_as_mcp(search_client, query, filters, expected_kind) -> None:
    client, repo = search_client
    response = client.get("/api/search", params={"q": query, **filters})
    assert response.is_success, response.text
    tool = mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn
    mcp = tool(query, repo_root=str(repo.repo_roots[0]), repo_scope="engagement", **filters)
    hits = response.json()["items"]
    assert {hit["record_type"] for hit in hits} == {expected_kind}
    assert [hit["artifact_id"] for hit in hits] == [hit["artifact_id"] for hit in mcp["items"]]
    for key, excluded in (("domain", "Business"), ("artifact_type", "goal")):
        if key in filters:
            narrowed = {**filters, key: [excluded]}
            rest_empty = client.get("/api/search", params={"q": query, **narrowed})
            assert rest_empty.is_success, rest_empty.text
            mcp_empty = tool(query, repo_root=str(repo.repo_roots[0]), repo_scope="engagement", **narrowed)
            assert rest_empty.json()["items"] == mcp_empty["items"] == []


def test_search_default_page_size_and_cursor_match_mcp(search_client) -> None:
    client, repo = search_client
    root = repo.repo_roots[0]
    for number in range(12):
        artifact_id = f"REQ@1000000050.Limit{number:02d}.paging-probe-{number}"
        path = root / "model" / "motivation" / "requirement" / f"{artifact_id}.md"
        _write(path, _entity_md(artifact_id, f"PagingProbe {number}"))
    repo.refresh()

    rest = client.get("/api/search", params={"q": "PagingProbe"}).json()
    tool = mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn
    mcp = tool("PagingProbe", repo_root=str(root), repo_scope="engagement")
    assert len(rest["items"]) == len(mcp["items"]) == 10
    assert rest["next_cursor"] == mcp["next_cursor"] and rest["next_cursor"] is not None
    assert [hit["artifact_id"] for hit in rest["items"]] == [hit["artifact_id"] for hit in mcp["items"]]
