"""A keyword search is revalidated by every write it can see: the model's, and a candidate's.

Search answers candidate architectures beside the indexed model, and a candidate write leaves the
model's generation where it was — a candidate is not model content. Validated by the generation
alone, a search would be told `304` (on REST) or served from the memo (on MCP) over a body missing
the candidate just written; dropping the validator instead left search uncached. Its validator now
covers the model, scratchpads and candidates (`ReadDependence`), and the candidate store announces
every write it makes, so each write moves it.

Through the ASGI stack and the registered MCP tool, with the real candidate write path, because the
property only exists where the store, the index's change broadcast and the two caches meet.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import notify_paths_changed, shared_artifact_index
from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.mcp.artifact_mcp.register_query_tools import READ_RESULT_CACHE
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app

WORD = "zephyrometer"
SEARCH_URL = f"/api/search?q={WORD}"
ENTITY_ID = "REQ@1000000911.CndSrc.unrelated-requirement"


def _entity(root: Path, name: str) -> Path:
    path = root / "projects" / "p" / "model" / "motivation" / "requirement" / f"{ENTITY_ID}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nartifact-id: {ENTITY_ID}\nartifact-type: requirement\nname: \"{name}\"\nversion: 0.1.0\n"
        f"status: active\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## {name}\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    root = tmp_path / "engagements" / "ENG-CNDSRC" / "architecture-repository"
    _entity(root, "Unrelated Requirement")
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    with TestClient(build_api_app(entities_router, connections_router)) as test_client:
        test_client.root = root  # type: ignore[attr-defined]
        yield test_client


def _candidates(client: TestClient) -> CandidateService:
    return CandidateService(client.root)  # type: ignore[attr-defined]


def _propose(client: TestClient, name: str = "Rework the widget") -> dict[str, Any]:
    return _candidates(client).create({"name": name, "description": f"Install a {WORD}."})


def _revalidate(client: TestClient, url: str, held: Any) -> Any:
    return client.get(url, headers={"If-None-Match": held.headers["etag"]})


def _names(body: dict[str, Any]) -> list[str]:
    return [hit["name"] for hit in body["items"]]


class TestOverRest:
    def test_a_candidate_just_written_is_found_on_revalidation(self, client: TestClient) -> None:
        held = client.get(SEARCH_URL)
        assert held.status_code == 200 and held.json()["items"] == []

        _propose(client)
        revalidated = _revalidate(client, SEARCH_URL, held)

        assert revalidated.status_code == 200, "a 304 here hides the candidate that was just written"
        assert [hit["record_type"] for hit in revalidated.json()["items"]] == ["candidate-architecture"]

    def test_renaming_a_candidate_renames_its_hit(self, client: TestClient) -> None:
        created = _propose(client)
        held = client.get(SEARCH_URL)
        assert _names(held.json()) == ["Rework the widget"]

        _candidates(client).edit(created["record"]["id"], created["version"], {"name": "Replace the widget"})
        revalidated = _revalidate(client, SEARCH_URL, held)

        assert revalidated.status_code == 200 and _names(revalidated.json()) == ["Replace the widget"]

    def test_deleting_a_candidate_stops_it_being_found(self, client: TestClient) -> None:
        created = _propose(client)
        held = client.get(SEARCH_URL)

        _candidates(client).delete(created["record"]["id"], based_on=created["version"])
        revalidated = _revalidate(client, SEARCH_URL, held)

        assert revalidated.status_code == 200 and revalidated.json()["items"] == []

    def test_a_model_write_still_moves_it(self, client: TestClient) -> None:
        url = "/api/search?q=Unrelated"
        held = client.get(url)
        assert _names(held.json()) == ["Unrelated Requirement"]

        notify_paths_changed([_entity(client.root, "Unrelated Requirement Renamed")])  # type: ignore[attr-defined]
        revalidated = _revalidate(client, url, held)

        assert revalidated.status_code == 200 and _names(revalidated.json()) == ["Unrelated Requirement Renamed"]

    def test_an_unchanged_search_is_still_answered_304(self, client: TestClient) -> None:
        held = client.get(SEARCH_URL)

        assert _revalidate(client, SEARCH_URL, held).status_code == 304

    def test_a_candidate_write_leaves_a_read_of_the_model_alone_valid(self, client: TestClient) -> None:
        held = client.get("/api/entities")

        _propose(client)

        assert _revalidate(client, "/api/entities", held).status_code == 304


def _search_over_mcp(client: TestClient, query: str = WORD) -> list[str]:
    tool: Any = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn  # noqa: SLF001
    answer = tool(query, repo_root=str(client.root), repo_scope="engagement")  # type: ignore[attr-defined]
    return [hit["name"] for hit in answer["items"]]


class TestOverMcp:
    def test_an_unchanged_search_is_served_from_the_memo(self, client: TestClient) -> None:
        _search_over_mcp(client)
        hits = READ_RESULT_CACHE.stats().hits

        _search_over_mcp(client)

        assert READ_RESULT_CACHE.stats().hits == hits + 1

    def test_a_candidate_just_written_is_found_by_the_memoised_tool(self, client: TestClient) -> None:
        assert _search_over_mcp(client) == []

        _propose(client)

        assert _search_over_mcp(client) == ["Rework the widget"], "the memo served the answer from before"

    def test_a_model_write_still_moves_it(self, client: TestClient) -> None:
        assert _search_over_mcp(client, "Unrelated") == ["Unrelated Requirement"]

        notify_paths_changed([_entity(client.root, "Unrelated Requirement Renamed")])  # type: ignore[attr-defined]

        assert _search_over_mcp(client, "Unrelated") == ["Unrelated Requirement Renamed"]

    def test_a_candidate_write_moves_the_search_stamp_and_not_the_models(self, client: TestClient) -> None:
        index = shared_artifact_index([client.root])  # type: ignore[attr-defined]
        before = index.read_model_version()

        _propose(client)

        after = index.read_model_version()
        assert after.scratchpads_and_candidates_etag != before.scratchpads_and_candidates_etag
        assert (after.etag, after.references_etag) == (before.etag, before.references_etag)
