"""A stress analysis's test set can be read however many stressors it holds: page by page, on REST and MCP.

Thirty test stressors judged on two architectures answered 40 KB against the 32 KB an MCP answer may
take, and the refusal named nothing to narrow it by, so the residuality the procedure ends on could not
be read. Held here on an analysis this test writes — thirty stressors, each a sentence, judged on the
naive architecture and an adapted one with a sentence of reasoning each — as a client is answered:

* the read is walked to its end at the default page and a few stressors at a time, no page refused;
* the pages together hold every stressor once, each with every verdict on it;
* every page states the standings of the whole test set, residuality included;
* REST answers the same pages; `fields` narrows a row over MCP, and a page too large to send is
  refused naming arguments the tool takes.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.repo_default_stress_analysis import STRESS_ANALYSIS_SCHEMA
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import candidates, documents, state, stress_evaluation
from tests.support.api_app import build_api_app
from tests.support.mcp_client_session import answer_as_a_client
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import repository_in

_STRESSORS = 30
_SENTENCE = (
    "the identity provider answers every request of the hour with a rate limit while the nightly import "
    "is still holding the tenant lock and the operators are asleep"
)


@pytest.fixture
def judged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, str, str]]:
    """An analysis whose test set holds `_STRESSORS` stressors, each judged on the naive and an adapted candidate."""
    root = repository_in(tmp_path)
    (root / ".arch-repo/documents/stress-analysis.json").write_text(json.dumps(STRESS_ANALYSIS_SCHEMA))
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for directory in ("model", "diagram-catalog/diagrams"):
        (enterprise / directory).mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        with TestClient(build_api_app(candidates.router, documents.router, stress_evaluation.router)) as client:
            start = {"title": "Stress analysis — wide", "naive": {"name": "N"}}
            started = client.post("/api/stress-analyses", json=start)
            assert started.status_code == 200, started.text
            document = started.json()["document"]
            naive = started.json()["naive_candidate"]["record"]["id"]
            adapted = client.post("/api/candidates", json={"record": {"name": "Adapted", "parent": naive}})
            assert adapted.status_code in (200, 201), adapted.text
            candidate = adapted.json()["record"]["id"]
            held = _rows(client, document, "stressors", [
                {"op": "add", "cells": {"stressor": f"Test stressor {number}: {_SENTENCE}", "set": "test"}}
                for number in range(_STRESSORS)
            ])
            _rows(client, document, "survival", [
                {"op": "add", "cells": {
                    "stressor": stressor, "architecture": architecture, "verdict": verdict, "usable": True,
                    "reasoning": f"Walked on the composed view: {_SENTENCE}",
                }}
                for stressor in held
                for architecture, verdict in (("naive", "fails"), (candidate, "survives"))
            ])
            yield client, document, candidate
    finally:
        reset_state_for_test()


def _rows(client: TestClient, document: str, table: str, rows: list[dict[str, object]]) -> list[str]:
    written = client.patch(f"/api/documents/{document}/tables/{table}", json={"rows": rows, "dry_run": False})
    assert written.status_code == 200, written.text
    return list(written.json()["added_row_ids"])


def _mcp_page(document: str, **arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_read, "analysis_test_set", artifact_id=document, **arguments)
    assert "error" not in answer, f"a page was refused: {str(answer)[:600]}"
    return answer


def _mcp_pages(document: str, **arguments: object) -> list[dict[str, Any]]:
    pages = [_mcp_page(document, **arguments)]
    while pages[-1]["next_cursor"] is not None:
        pages.append(_mcp_page(document, **arguments, cursor=pages[-1]["next_cursor"]))
        assert pages[-1]["items"], "a page before the last held nothing"
    return pages


def _rest_pages(client: TestClient, document: str, limit: int) -> list[dict[str, Any]]:
    path = f"/api/stress-analyses/{document}/test-set"
    pages = [client.get(path, params={"limit": limit}).json()]
    while pages[-1]["next_cursor"] is not None:
        pages.append(client.get(path, params={"limit": limit, "cursor": pages[-1]["next_cursor"]}).json())
    return pages


@pytest.mark.parametrize("arguments", [{}, {"limit": 4}], ids=["default-page", "four-stressors"])
def test_the_pages_together_hold_every_stressor_with_its_verdicts(
    judged: tuple[TestClient, str, str], arguments: dict[str, object],
) -> None:
    _client, document, candidate = judged

    pages = _mcp_pages(document, **arguments)

    rows = [row for page in pages for row in page["items"]]
    assert len(pages) > 1, "the test set is larger than one page"
    assert [row["stressor"].split(":")[0] for row in rows] == [f"Test stressor {n}" for n in range(_STRESSORS)]
    assert all(
        [(one["architecture"], one["verdict"]) for one in row["verdicts"]]
        == [("naive", "fails"), (candidate, "survives")]
        for row in rows
    )
    assert pages[0]["total"] == _STRESSORS == len({row["id"] for row in rows})


def test_every_page_states_the_residuality_of_the_whole_test_set(judged: tuple[TestClient, str, str]) -> None:
    _client, document, candidate = judged

    pages = _mcp_pages(document, limit=7)

    for page in pages:
        standing = next(one for one in page["architectures"] if one["architecture"] == candidate)
        assert (standing["usable"], standing["judged"], standing["residuality"]) == (_STRESSORS, _STRESSORS, 1.0)
        assert page["stage"]["naive_judged"] is True


def test_rest_answers_the_same_pages(judged: tuple[TestClient, str, str]) -> None:
    client, document, _candidate = judged

    over_rest = _rest_pages(client, document, limit=7)

    assert len(over_rest) > 1
    assert over_rest == _mcp_pages(document, limit=7)
    assert len(_rest_pages(client, document, limit=200)) == 1, "a page of the largest size holds this test set whole"


def test_fields_narrow_a_row_and_keep_the_standings(judged: tuple[TestClient, str, str]) -> None:
    _client, document, _candidate = judged

    page = _mcp_page(document, limit=5, fields=["id"])

    assert all(set(row) == {"id"} for row in page["items"]) and len(page["items"]) == 5
    assert page["architectures"] and page["next_cursor"] is not None


def test_a_page_too_large_to_send_is_refused_naming_arguments_the_tool_takes(
    judged: tuple[TestClient, str, str],
) -> None:
    _client, document, _candidate = judged

    refused = answer_as_a_client(mcp_read, "analysis_test_set", artifact_id=document, limit=200)

    assert refused["error"]["code"] == "response_too_large", "the whole test set is more than one answer holds"
    assert refused["error"]["details"]["narrow_by"] == ["limit", "fields"]
