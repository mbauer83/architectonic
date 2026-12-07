"""The modification stamp reaches every read surface, and `/api/entities` can order by it.

A "last modified" column is only trustworthy if the whole population is ordered before the
page slice — otherwise page 1 of 10 shows the newest of 50 arbitrary rows and looks like the
newest of 500. These tests pin the field's presence on every surface and the ordering's scope,
both by calling the handlers and by requesting them over HTTP.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest
from fastapi import Request

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.baseline_standing import BASELINE
from src.domain.paging import PageRequest
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers._listing_query import ListingRequest
from src.infrastructure.rest.routers._search_hits import search_hit_to_dict
from tests.support.api_app import build_api_app

_STAMPS = {
    "REQ@1000000001.OldAAA.oldest-requirement": "2026-01-01T00:00:00Z",
    "REQ@1000000002.MidAAA.middle-requirement": "2026-04-01T00:00:00Z",
    "REQ@1000000003.NewAAA.newest-requirement": "2026-07-24T09:15:00Z",
}


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _entity_md(artifact_id: str, name: str, stamp: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: requirement
name: "{name}"
version: 0.1.0
status: active
last-updated: '{stamp}'
---

<!-- §content -->

## {name}

Test entity.
"""


def _diagram_puml(artifact_id: str, stamp: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: diagram
name: "Stamped Diagram"
diagram-type: archimate-motivation
version: 0.1.0
status: draft
last-updated: '{stamp}'
---
@startuml
@enduml
"""


def _document_md(artifact_id: str, stamp: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: document
doc-type: adr
title: "Stamped Decision"
version: 0.1.0
status: draft
last-updated: '{stamp}'
---

## Context

Body.
"""


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-STAMP" / "architecture-repository"
    for artifact_id, stamp in _STAMPS.items():
        _write(root / "model" / "motivation" / "requirement" / f"{artifact_id}.md",
               _entity_md(artifact_id, artifact_id.split(".")[-1], stamp))
    _write(root / "diagram-catalog" / "diagrams" / "motivation" / "ARC@1000000004.DiaAAA.stamped.puml",
           _diagram_puml("ARC@1000000004.DiaAAA.stamped", "2026-05-05T05:05:05Z"))
    _write(root / "docs" / "adr" / "ADR@1000000005.DocAAA.stamped.md",
           _document_md("ADR@1000000005.DocAAA.stamped", "2026-06-06T06:06:06Z"))
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    return root


def _listing(sort: str | None = None, order: str = "asc", updated_since: str | None = None) -> ListingRequest:
    return ListingRequest(sort=sort, order=order, updated_since=updated_since)  # type: ignore[arg-type]


def _list_entities(**kwargs: str) -> dict:
    from src.infrastructure.rest.routers.entities.router import list_entities

    return list_entities(
        request=cast("Request", None), page=PageRequest(limit=200), listing=_listing(**kwargs),
        catalogs=process_runtime_catalogs(),
    )


def _stamp_by_id(items: list[dict]) -> dict[str, str | None]:
    return {row["artifact_id"]: row.get("last_updated") for row in items}


class TestFieldPresence:
    def test_entity_list_rows_carry_the_stamp(self, repo_root: Path) -> None:
        stamps = _stamp_by_id(_list_entities()["items"])
        assert stamps == _STAMPS

    def test_entity_detail_carries_the_stamp(self, repo_root: Path) -> None:
        from src.infrastructure.rest.routers.entities.router import read_entity

        detail = read_entity(
            artifact_id="REQ@1000000003.NewAAA.newest-requirement",
            catalogs=process_runtime_catalogs(),
        )
        assert detail["last_updated"] == "2026-07-24T09:15:00Z"

    def test_diagram_list_and_detail_carry_the_stamp(self, repo_root: Path) -> None:
        from src.infrastructure.rest.routers.diagrams.router import list_diagrams

        (row,) = list_diagrams(page=PageRequest(), listing=_listing())["items"]
        assert row["last_updated"] == "2026-05-05T05:05:05Z"

        detail = gui_state.get_repo().read_artifact("ARC@1000000004.DiaAAA.stamped", mode="full")
        assert detail is not None
        assert detail["last_updated"] == "2026-05-05T05:05:05Z"

    def test_document_list_and_detail_carry_the_stamp(self, repo_root: Path) -> None:
        from src.infrastructure.rest.routers.documents import list_documents

        (row,) = list_documents(paging=PageRequest(limit=200), listing=_listing())["items"]
        assert row["last_updated"] == "2026-06-06T06:06:06Z"

        detail = gui_state.get_repo().read_artifact("ADR@1000000005.DocAAA.stamped", mode="full")
        assert detail is not None
        assert detail["last_updated"] == "2026-06-06T06:06:06Z"

    def test_search_hits_carry_the_stamp(self, repo_root: Path) -> None:
        result = gui_state.get_repo().search_artifacts("requirement", limit=10)
        serialized = [search_hit_to_dict(hit, standing=BASELINE) for hit in result.hits]
        assert serialized
        assert all("last_updated" in hit for hit in serialized)

    def test_mcp_summaries_carry_the_stamp(self, repo_root: Path) -> None:
        from dataclasses import asdict

        summaries = gui_state.get_repo().list_artifacts(
            include_entities=True, include_diagrams=True, include_documents=True,
        )
        by_id = {s.artifact_id: asdict(s)["last_updated"] for s in summaries}
        assert by_id["REQ@1000000001.OldAAA.oldest-requirement"] == "2026-01-01T00:00:00Z"
        assert by_id["ARC@1000000004.DiaAAA.stamped"] == "2026-05-05T05:05:05Z"
        assert by_id["ADR@1000000005.DocAAA.stamped"] == "2026-06-06T06:06:06Z"


class TestOrdering:
    def test_ascending_and_descending_round_trip(self, repo_root: Path) -> None:
        ascending = [row["artifact_id"] for row in _list_entities(sort="last_updated", order="asc")["items"]]
        descending = [row["artifact_id"] for row in _list_entities(sort="last_updated", order="desc")["items"]]
        assert ascending == list(_STAMPS)
        assert descending == list(reversed(list(_STAMPS)))

    def test_ordering_spans_the_population_not_the_page(self, repo_root: Path) -> None:
        from src.infrastructure.rest.routers.entities.router import list_entities

        page = list_entities(
            request=cast("Request", None), listing=_listing("last_updated", "desc"),
            page=PageRequest(limit=1), catalogs=process_runtime_catalogs(),
        )
        assert page["total"] == len(_STAMPS)
        assert [row["artifact_id"] for row in page["items"]] == ["REQ@1000000003.NewAAA.newest-requirement"]

    def test_unknown_sort_field_still_returns_the_full_list(self, repo_root: Path) -> None:
        payload = _list_entities(sort="conn_total", order="desc")
        assert {row["artifact_id"] for row in payload["items"]} == set(_STAMPS)

    def test_unstamped_entities_sort_last(self, repo_root: Path) -> None:
        unstamped = "REQ@1000000006.BarAAA.unstamped-requirement"
        _write(
            repo_root / "model" / "motivation" / "requirement" / f"{unstamped}.md",
            "---\nartifact-id: " + unstamped + "\nartifact-type: requirement\nname: Unstamped\n"
            "version: 0.1.0\nstatus: active\n---\n\n<!-- §content -->\n\n## Unstamped\n\nBody.\n",
        )
        everything = ArtifactRepository(shared_artifact_index([repo_root]), scope=UNRESTRICTED)
        gui_state.init_state(everything, repo_root, None)

        for order in ("asc", "desc"):
            rows = _list_entities(sort="last_updated", order=order)["items"]
            assert rows[-1]["artifact_id"] == unstamped


class TestOverHttp:
    """The same ordering, requested the way a browser requests it.

    Calling the handler directly skips FastAPI's query parsing, which is exactly where a
    parameter name or type mismatch would hide — so the ordering is also exercised over the
    real HTTP surface.
    """

    @pytest.fixture()
    def client(self, repo_root: Path):
        from starlette.testclient import TestClient

        from src.infrastructure.app_bootstrap import install_module_registry
        from src.infrastructure.rest.routers.entities.router import router as entities_router

        app = build_api_app(entities_router)
        install_module_registry(app)
        return TestClient(app)

    def test_sort_and_order_round_trip_over_http(self, client) -> None:
        body = client.get("/api/entities", params={"sort": "last_updated", "order": "desc"}).json()
        assert [row["artifact_id"] for row in body["items"]] == list(reversed(list(_STAMPS)))
        assert all(row["last_updated"] for row in body["items"])

    def test_the_cursor_walks_a_sorted_list_whole_and_once(self, client) -> None:
        """R.9 — pages are continued by `next_cursor`, and a row carries no machine-local path."""
        seen: list[str] = []
        params: dict[str, object] = {"sort": "last_updated", "order": "desc", "limit": 1}
        while True:
            body = client.get("/api/entities", params=params).json()
            assert all("path" not in row for row in body["items"])
            seen.extend(row["artifact_id"] for row in body["items"])
            if body.get("next_cursor") is None:  # absent on the last page of a null-omitting read
                break
            params = {**params, "cursor": body["next_cursor"]}

        assert seen == list(reversed(list(_STAMPS)))

    def test_paging_a_sorted_list_over_http(self, client) -> None:
        body = client.get(
            "/api/entities", params={"sort": "last_updated", "order": "asc", "limit": 2},
        ).json()
        assert body["total"] == len(_STAMPS)
        assert [row["artifact_id"] for row in body["items"]] == list(_STAMPS)[:2]

    def test_unsorted_request_over_http_still_carries_the_stamp(self, client) -> None:
        body = client.get("/api/entities").json()
        assert {row["artifact_id"]: row["last_updated"] for row in body["items"]} == _STAMPS


def _mcp_list(**arguments: object) -> dict:
    return mcp.mcp_read._tool_manager._tools["artifact_query_list_artifacts"].fn(**arguments)


class TestWhatChangedSince:
    """`updated_since` and `sort` on every list, REST and MCP, through one application function."""

    @pytest.fixture()
    def client(self, repo_root: Path):
        from starlette.testclient import TestClient

        from src.infrastructure.app_bootstrap import install_module_registry
        from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
        from src.infrastructure.rest.routers.documents import router as documents_router
        from src.infrastructure.rest.routers.entities.router import router as entities_router

        app = build_api_app(entities_router, documents_router, diagrams_router)
        install_module_registry(app)
        return TestClient(app)

    def test_the_entity_list_keeps_what_was_written_at_or_after_the_moment(self, client) -> None:
        body = client.get("/api/entities", params={"updated_since": "2026-04-01T00:00:00Z"}).json()

        assert {row["artifact_id"] for row in body["items"]} == {
            "REQ@1000000002.MidAAA.middle-requirement", "REQ@1000000003.NewAAA.newest-requirement",
        }
        assert body["total"] == 2

    def test_a_date_is_its_first_second_and_an_offset_is_taken_to_utc(self, client) -> None:
        by_date = client.get("/api/entities", params={"updated_since": "2026-07-24"}).json()
        by_offset = client.get("/api/entities", params={"updated_since": "2026-07-24T11:00:00+02:00"}).json()

        assert [row["artifact_id"] for row in by_date["items"]] == ["REQ@1000000003.NewAAA.newest-requirement"]
        assert [row["artifact_id"] for row in by_offset["items"]] == ["REQ@1000000003.NewAAA.newest-requirement"]

    def test_a_window_that_is_not_a_date_is_refused(self, client) -> None:
        answer = client.get("/api/entities", params={"updated_since": "last tuesday"})

        assert answer.status_code == 422
        assert "updated_since" in answer.text

    def test_documents_and_diagrams_take_the_window_and_the_order(self, client) -> None:
        late = client.get("/api/documents", params={"updated_since": "2026-06-01"}).json()
        early = client.get("/api/documents", params={"updated_since": "2026-07-01"}).json()
        diagrams = client.get("/api/diagrams", params={"sort": "last_updated", "updated_since": "2026-05-05"}).json()

        assert [row["artifact_id"] for row in late["items"]] == ["ADR@1000000005.DocAAA.stamped"]
        assert early["items"] == []
        assert [row["artifact_id"] for row in diagrams["items"]] == ["ARC@1000000004.DiaAAA.stamped"]

    def test_the_mcp_list_sorts_and_answers_what_changed_since(self, repo_root: Path) -> None:
        answer = _mcp_list(
            repo_root=str(repo_root), repo_scope="engagement",
            include_record_types=["entities", "diagrams", "documents"],
            sort="last_updated", order="desc", updated_since="2026-04-01",
        )

        assert [row["artifact_id"] for row in answer["items"]] == [
            "REQ@1000000003.NewAAA.newest-requirement", "ADR@1000000005.DocAAA.stamped",
            "ARC@1000000004.DiaAAA.stamped", "REQ@1000000002.MidAAA.middle-requirement",
        ]

    def test_the_mcp_list_refuses_a_window_that_is_not_a_date(self, repo_root: Path) -> None:
        with pytest.raises(ValueError, match="updated_since"):
            _mcp_list(repo_root=str(repo_root), updated_since="yesterday")
