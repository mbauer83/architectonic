"""Tests for the GUI entity_search and admin router endpoints.

entity_search: GET /api/artifact-search, /api/reference-search.
admin: GET /admin/api/server-info.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.admin import router as admin_router
from src.infrastructure.rest.routers.entities.search import _reference_position
from src.infrastructure.rest.routers.entities.search import router as entity_search_router
from tests.support.api_app import build_api_app

httpx = pytest.importorskip("httpx")


# ── helpers ───────────────────────────────────────────────────────────────────

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


ENT_ID = "REQ@1000000040.EntSch.search-entity"
DIAG_ID = "DIAG@1000000040.DiagSch.search-diagram"
DOC_ID = "ADR@1000000040.DocSch.search-document"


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

Test entity for search.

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


def _diagram_md(artifact_id: str, name: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: diagram
diagram-type: archimate-application
name: "{name}"
version: 0.1.0
status: draft
last-updated: '2026-01-01'
---
@startuml
component "A" as a
@enduml
"""


def _doc_md(artifact_id: str, title: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: document
doc-type: adr
title: "{title}"
version: 0.1.0
status: draft
last-updated: '2026-01-01'
---

# {title}

Body text.
"""


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def populated_root(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-SRCH" / "architecture-repository"
    _write(root / "model" / "motivation" / "requirement" / f"{ENT_ID}.md", _entity_md(ENT_ID, "Search Entity"))
    _write(root / "diagram-catalog" / "diagrams" / f"{DIAG_ID}.md", _diagram_md(DIAG_ID, "Search Diagram"))
    _write(root / "docs" / "adrs" / f"{DOC_ID}.md", _doc_md(DOC_ID, "Search Document"))
    return root


@pytest.fixture()
def sync_client(populated_root: Path):
    from starlette.testclient import TestClient

    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.dependencies import runtime_catalogs_dependency

    repo = ArtifactRepository(shared_artifact_index([populated_root]), scope=UNRESTRICTED)
    gui_state.init_state(repo, populated_root, None)
    app = build_api_app(entity_search_router)
    catalogs = build_runtime_catalogs(get_module_registry())
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: catalogs
    return TestClient(app)


@pytest.fixture()
def admin_client(populated_root: Path):
    from starlette.testclient import TestClient

    repo = ArtifactRepository(shared_artifact_index([populated_root]), scope=UNRESTRICTED)
    gui_state.init_state(repo, populated_root, None)
    app = build_api_app(admin_router)
    return TestClient(app)


# ── _reference_position ──────────────────────────────────────────────────────


class TestReferencePosition:
    def test_empty_query_returns_rank_3(self) -> None:
        tier, _, _ = _reference_position("")({"name": "My Entity", "artifact_id": "REQ@1.AA.my-entity"})
        assert tier == "3"

    def test_exact_name_match_returns_rank_0(self) -> None:
        tier, _, _ = _reference_position("my entity")({"name": "My Entity", "artifact_id": "REQ@1.AA.my-entity"})
        assert tier == "0"

    def test_prefix_match_returns_rank_1(self) -> None:
        tier, _, _ = _reference_position("my en")({"name": "My Entity", "artifact_id": "REQ@1.AA.my-entity"})
        assert tier == "1"

    def test_no_match_returns_rank_2(self) -> None:
        tier, _, _ = _reference_position("xyz-no-match")({"name": "Foo Bar", "artifact_id": "REQ@1.AA.foo"})
        assert tier == "2"


# ── GET /api/artifact-search ──────────────────────────────────────────────────


class TestArtifactSearch:
    def test_returns_hits(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search")
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "query" in data

    def test_entity_hit_included(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search")
        assert r.status_code == 200
        ids = [h["artifact_id"] for h in r.json()["items"]]
        assert ENT_ID in ids

    def test_with_limit(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search&limit=5")
        assert r.status_code == 200
        assert len(r.json()["items"]) <= 5

    def test_with_include_connections(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search&include_connections=true")
        assert r.status_code == 200

    def test_with_include_diagrams_false(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search&include_diagrams=false")
        assert r.status_code == 200

    def test_with_include_documents_false(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=Search&include_documents=false")
        assert r.status_code == 200

    def test_query_no_match(self, sync_client) -> None:
        r = sync_client.get("/api/artifact-search?q=xyzzy_no_match_123_unique")
        assert r.status_code == 200
        assert isinstance(r.json()["items"], list)


# ── GET /api/reference-search ─────────────────────────────────────────────────


class TestReferenceSearch:
    def test_all_kinds(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=Search")
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "query" in data

    def test_entity_kind_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=Search&kind=entity")
        assert r.status_code == 200
        for h in r.json()["items"]:
            assert h["record_type"] == "entity"

    def test_diagram_kind_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=Search&kind=diagram")
        assert r.status_code == 200
        for h in r.json()["items"]:
            assert h["record_type"] == "diagram"

    def test_document_kind_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=Search&kind=document")
        assert r.status_code == 200
        for h in r.json()["items"]:
            assert h["record_type"] == "document"

    def test_domain_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=&domains=motivation")
        assert r.status_code == 200

    def test_entity_type_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=&entity_types=requirement")
        assert r.status_code == 200

    def test_doc_type_filter(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=Search&doc_types=adr")
        assert r.status_code == 200

    def test_empty_query_returns_all(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search")
        assert r.status_code == 200

    def test_limit_respected(self, sync_client) -> None:
        r = sync_client.get("/api/reference-search?q=&limit=1")
        assert r.status_code == 200
        assert len(r.json()["items"]) <= 1

    def test_a_hit_names_its_file_within_its_repository(self, sync_client) -> None:
        """What a document's relative link is built from — never the machine-local absolute path."""
        hits = sync_client.get("/api/reference-search?q=Search").json()["items"]

        assert {hit["path"] for hit in hits} == {
            f"model/motivation/requirement/{ENT_ID}.md",
            f"diagram-catalog/diagrams/{DIAG_ID}.md",
            f"docs/adrs/{DOC_ID}.md",
        }


# ── paging: each search continues by cursor ───────────────────────────────────


def _walk(client, address: str) -> tuple[list[str], int]:
    """Every hit of a search for "Search", one per page, and the total the first page stated."""
    seen: list[str] = []
    cursor: str | None = None
    total: int | None = None
    for _ in range(20):
        asked = {"q": "Search", "limit": 1, **({"cursor": cursor} if cursor else {})}
        page = client.get(address, params=asked).json()
        total = page["total"] if total is None else total
        seen.extend(hit["artifact_id"] for hit in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            return seen, total
    raise AssertionError("the cursor did not reach the end")


@pytest.mark.parametrize("address", ["/api/artifact-search", "/api/reference-search"])
def test_walking_one_hit_at_a_time_visits_what_one_page_holds(sync_client, address: str) -> None:
    first = sync_client.get(address, params={"q": "Search", "limit": 50}).json()
    whole = [hit["artifact_id"] for hit in first["items"]]

    walked, _total = _walk(sync_client, address)

    assert len(whole) > 1
    assert walked == whole


def test_the_reference_search_states_how_many_match(sync_client) -> None:
    walked, total = _walk(sync_client, "/api/reference-search")

    assert total == len(walked) == 3


def test_the_display_search_names_no_file(sync_client) -> None:
    hits = sync_client.get("/api/artifact-search?q=Search").json()["items"]

    assert hits
    assert all("path" not in hit for hit in hits)


# ── admin server-info ─────────────────────────────────────────────────────────


class TestAdminServerInfo:
    def test_returns_server_info(self, admin_client) -> None:
        r = admin_client.get("/admin/api/server-info")
        assert r.status_code == 200
        data = r.json()
        assert "admin_mode" in data
        assert "read_only" in data
        assert data["admin_mode"] is False

    def test_enterprise_root_none_when_not_configured(self, admin_client) -> None:
        r = admin_client.get("/admin/api/server-info")
        assert r.status_code == 200
        assert r.json()["enterprise_root"] is None

    def test_engagement_root_set(self, admin_client, populated_root: Path) -> None:
        r = admin_client.get("/admin/api/server-info")
        assert r.status_code == 200
        assert r.json()["engagement_root"] is not None
