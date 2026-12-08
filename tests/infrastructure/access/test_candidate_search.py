"""Keyword search sees candidate prose only within the candidate list's reach."""

import json
from typing import Any

import pytest

from src.infrastructure.candidates.service import CandidateService
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from tests.support.tool_calls import called_as
from tests.support.withheld_requirements import GOAL, RestrictedReader, corpus, restricted_reader, serve

QUERY = "zephyrometer"
OPERATION_WORD = "quincunx"
NO_CANDIDATES = """
forbid(principal, action == Action::"read", resource)
when { resource is Collection && resource.kind == ArtifactKind::"candidate-architecture" };
"""
Readers = tuple[RestrictedReader, RestrictedReader, str, str]


@pytest.fixture(scope="module")
def readers(tmp_path_factory: pytest.TempPathFactory) -> Readers:
    path = tmp_path_factory.mktemp("candidate-search")
    root = corpus(path)
    service = CandidateService(root)
    described = service.create(
        {"name": "Rework the widget", "description": f"Install a {QUERY}.", "scope": [GOAL]},
        [{"op": "edit_entity", "artifact_id": GOAL, "field": "name", "value": OPERATION_WORD}],
    )
    reasoned = service.create({"name": "Keep the widget", "rationale": f"The {QUERY} is optional."}, [])
    for mode in ("allowed", "denied"):
        (path / mode).mkdir()
    return (
        restricted_reader(path / "allowed", root),
        restricted_reader(path / "denied", root, policies=NO_CANDIDATES),
        described["record"]["id"],
        reasoned["record"]["id"],
    )


def _search(reader: RestrictedReader, surface: str, query: str, **filters: object) -> dict[str, Any]:
    serve(reader.root)
    if surface == "REST":
        browser = reader.accounts.client()
        assert reader.accounts.log_in(browser, "wendy").status_code == 200
        result = browser.get("/api/search", params={"q": query, **filters})
        assert result.status_code == 200, result.text
        return result.json()
    filters["fields"] = ["artifact_id", "name", "record_type", "description"]
    wire = json.loads(called_as(
        reader.accounts, reader.wendy, mcp_read, "artifact_query_search_artifacts",
        {"query": query, **filters}, reader.root,
    ))
    assert not wire.get("isError"), wire
    return wire["structuredContent"]


@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_candidate_description_is_searchable(readers: Readers, surface: str) -> None:
    allowed, _, described, _ = readers
    answer = _search(allowed, surface, QUERY)
    hit = next((row for row in answer["items"] if row["artifact_id"] == described), None)
    assert hit is not None, answer
    assert hit["record_type"] == "candidate-architecture"
    assert QUERY in hit["description"]
    assert OPERATION_WORD not in json.dumps(answer)


@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_candidate_hits_do_not_change_a_denied_readers_page(readers: Readers, surface: str) -> None:
    allowed, denied, _, _ = readers
    assert _search(allowed, surface, QUERY)["total"] > 0
    answer = _search(denied, surface, QUERY)
    assert (answer["items"], answer["total"], answer.get("next_cursor")) == ([], 0, None)


@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_operation_words_do_not_match_candidates(readers: Readers, surface: str) -> None:
    allowed, _, _, _ = readers
    assert _search(allowed, surface, QUERY)["total"] > 0
    answer = _search(allowed, surface, OPERATION_WORD)
    assert (answer["items"], answer["total"], answer.get("next_cursor")) == ([], 0, None)


@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_candidate_filter_pages_description_and_rationale_matches(readers: Readers, surface: str) -> None:
    allowed, _, described, reasoned = readers
    filters = {"include_record_types": ["candidate-architectures"], "limit": 1}
    first = _search(allowed, surface, QUERY, **filters)
    assert first["next_cursor"]
    second = _search(allowed, surface, QUERY, cursor=first["next_cursor"], **filters)
    assert {row["artifact_id"] for row in first["items"] + second["items"]} == {described, reasoned}
    assert second["total"] == 2


@pytest.mark.parametrize("surface", ["REST", "MCP"])
def test_an_artifact_type_filter_excludes_candidates(readers: Readers, surface: str) -> None:
    allowed, _, _, _ = readers
    answer = _search(allowed, surface, QUERY, artifact_type="standard")
    assert (answer["items"], answer["total"], answer["next_cursor"]) == ([], 0, None)
