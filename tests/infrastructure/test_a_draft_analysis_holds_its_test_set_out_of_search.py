"""A stress analysis in draft is found by its design stressors and not by its test set, on every search path.

The test set is held apart from the work it judges, and search is part of that work. While the analysis
is a draft, a test stressor's words, a tick of one and a verdict on one find nothing; once its status
leaves draft they find the analysis, and returning it to draft holds them out again. The same holds over
REST and MCP, over the full-text index and the scored path, and for the passage semantic search embeds.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts._search import search
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.scoring import score_document, tokenize
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.corpus_text import embeddable_text
from src.domain.repository.repo_default_stress_analysis import STRESS_ANALYSIS_SCHEMA
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.artifact_index.service import ArtifactIndex
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import candidates, documents, state, stress_evaluation
from src.infrastructure.rest.routers.connections.router import router as connections_router
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import repository_in

DESIGN_WORD = "quasarflood"
TEST_WORD = "zephyrquake"
TICK_WORD = "glimmerfault"
VERDICT_WORD = "obsidianreasoning"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    root = repository_in(tmp_path)
    (root / ".arch-repo/documents/stress-analysis.json").write_text(json.dumps(STRESS_ANALYSIS_SCHEMA))
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        app = build_api_app(candidates.router, documents.router, stress_evaluation.router, connections_router)
        with TestClient(app) as served:
            served.root = root  # type: ignore[attr-defined]
            yield served
    finally:
        reset_state_for_test()


def _rows(client: TestClient, document: str, table: str, rows: list[dict[str, object]]) -> list[str]:
    written = client.patch(f"/api/documents/{document}/tables/{table}", json={"rows": rows, "dry_run": False})
    assert written.status_code == 200, written.text
    return list(written.json()["added_row_ids"])


def _analysis(client: TestClient) -> str:
    """A draft analysis with a design stressor, a test stressor, a tick of each and a verdict on the test one."""
    started = client.post("/api/stress-analyses", json={"title": "Stress analysis — search", "naive": {"name": "N"}})
    assert started.status_code == 200, started.text
    document = str(started.json()["document"])
    design, test = _rows(client, document, "stressors", [
        {"op": "add", "cells": {"stressor": f"A {DESIGN_WORD} on the ingest", "set": "design"}},
        {"op": "add", "cells": {"stressor": f"A {TEST_WORD} in the region", "set": "test"}},
    ])
    _rows(client, document, "incidence", [
        {"op": "add", "cells": {"stressor": design, "component": "ingest", "note": "the design tick"}},
        {"op": "add", "cells": {"stressor": test, "component": "store", "note": f"a {TICK_WORD} here"}},
    ])
    _rows(client, document, "survival", [
        {"op": "add", "cells": {"stressor": test, "architecture": "naive", "verdict": "fails", "usable": True,
                                "reasoning": f"{VERDICT_WORD} on the composed view"}},
    ])
    return document


def _set_status(client: TestClient, document: str, status: str) -> None:
    edited = client.patch(f"/api/documents/{document}", json={"status": status, "dry_run": False})
    assert edited.status_code == 200, edited.text


def _found_over_rest(client: TestClient, word: str) -> set[str]:
    answer = client.get(f"/api/search?q={word}")
    assert answer.status_code == 200, answer.text
    return {hit["artifact_id"] for hit in answer.json()["items"]}


def _found_over_mcp(client: TestClient, word: str) -> set[str]:
    tool: Any = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn  # noqa: SLF001
    answer = tool(word, repo_root=str(client.root), repo_scope="engagement")  # type: ignore[attr-defined]
    return {hit["artifact_id"] for hit in answer["items"]}


def _found(client: TestClient, word: str) -> tuple[bool, bool]:
    return (bool(_found_over_rest(client, word)), bool(_found_over_mcp(client, word)))


def test_a_draft_analysis_is_found_by_a_design_stressor_and_not_by_its_test_set(client: TestClient) -> None:
    document = _analysis(client)

    assert document in _found_over_rest(client, DESIGN_WORD)
    assert document in _found_over_mcp(client, DESIGN_WORD)
    for held in (TEST_WORD, TICK_WORD, VERDICT_WORD):
        assert _found(client, held) == (False, False), held


def test_leaving_draft_puts_the_test_set_into_search_and_returning_holds_it_out_again(client: TestClient) -> None:
    document = _analysis(client)

    _set_status(client, document, "accepted")
    for held in (TEST_WORD, TICK_WORD, VERDICT_WORD):
        assert document in _found_over_rest(client, held), held
        assert document in _found_over_mcp(client, held), held

    _set_status(client, document, "draft")
    for held in (TEST_WORD, TICK_WORD, VERDICT_WORD):
        assert _found(client, held) == (False, False), held
    assert document in _found_over_rest(client, DESIGN_WORD)


def test_every_search_path_reads_the_same_held_out_text(client: TestClient) -> None:
    """The full-text index, the scored path and the passage semantic search embeds, each on its own."""
    document = _analysis(client)
    repo = state.get_repo()
    record = repo.get_document(document)
    assert record is not None
    store = shared_artifact_index([client.root])  # type: ignore[attr-defined]

    def full_text(word: str) -> bool:
        hits = store.search_fts(word, limit=10, kinds=frozenset({"documents"}))
        return any(hit[0] == document for hit in hits)

    def scored(word: str) -> bool:
        return score_document(record, word, tokenize(word)) > 0

    assert (full_text(DESIGN_WORD), scored(DESIGN_WORD)) == (True, True)
    assert (full_text(TEST_WORD), scored(TEST_WORD)) == (False, False)
    assert DESIGN_WORD in embeddable_text(record) and TEST_WORD not in embeddable_text(record)
    # What is held out is search's text alone: the document itself still holds its test set.
    assert TEST_WORD in record.content_text
    assert not search(store, None, TEST_WORD, included_kinds=frozenset({"documents"})).hits


def test_an_index_built_from_the_files_holds_the_test_set_out_as_the_write_did(client: TestClient) -> None:
    """The scan that builds an index and the refresh after a write are two readers of one document."""
    document = _analysis(client)
    rebuilt = ArtifactIndex([client.root])  # type: ignore[attr-defined]
    written = shared_artifact_index([client.root]).get_document(document)  # type: ignore[attr-defined]
    scanned = rebuilt.get_document(document)

    assert scanned is not None and written is not None
    assert scanned.searchable_text == written.searchable_text
    assert TEST_WORD not in scanned.searchable_text and DESIGN_WORD in scanned.searchable_text
