"""A write of a candidate answers an agent what the call changed, and an application what to act on.

Before, every write answered the candidate's whole record: recording one property on a candidate of
ninety operations answered all ninety again, and an apply answered every operation's standing. Held here
on a candidate this test records, as a client is answered — through a session:

* a record, an edit and a create answer the operations and header fields the call changed, with counts
  and the new version, and stay small however much the candidate holds;
* `detail='full'` answers the whole record, as REST's receipt does;
* a dry run of the apply answers how many operations stand where and only those to act on;
* the candidate's operations, and their standings, are read a page at a time, every page inside the
  budget and none lost — the standings on both surfaces.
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
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.response_size import ResponseBudget
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.rest.routers import candidates, state
from tests.support.api_app import build_api_app
from tests.support.mcp_client_session import answer_as_a_client
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import repository_in

_RECORDED = 90
_SMALL = 4_000
"""Bytes a receipt of one edit stays under, as JSON: a few hundred in fact, against 30 KB for the record."""


def _creates(count: int) -> list[dict[str, Any]]:
    return [
        {"op": "create_entity", "fields": {
            "artifact_type": "application-component", "name": f"Planned Part {number}", "group": "uncategorized",
            "summary": f"What part {number} is for, said in a sentence long enough to be one.",
        }}
        for number in range(count)
    ]


@pytest.fixture
def root(tmp_path: Path) -> Iterator[Path]:
    repo = repository_in(tmp_path)
    state.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        yield repo
    finally:
        reset_state_for_test()


def _write(tool: str, root: Path, **arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_write, tool, repo_root=str(root), **arguments)
    assert "error" not in answer, str(answer)[:600]
    return answer


def _read(tool: str, root: Path, **arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_read, tool, repo_root=str(root), **arguments)
    assert "error" not in answer, str(answer)[:600]
    return answer


@pytest.fixture
def large(root: Path) -> dict[str, Any]:
    """A candidate recording `_RECORDED` creates: its create's receipt."""
    return _write("candidate_create", root, record={"name": "A Large Change"}, operations=_creates(_RECORDED))


def _size(answer: dict[str, Any]) -> int:
    return len(json.dumps(answer))


def _pages(read_page: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        page = read_page(cursor)
        rows.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            assert page["total"] == len(rows)
            return rows


def _operations(root: Path, ref: str) -> list[dict[str, Any]]:
    return _pages(lambda cursor: _read("candidate_read", root, artifact_id=ref, cursor=cursor))


def test_a_create_answers_what_it_recorded_once_and_counts_it(large: dict[str, Any]) -> None:
    assert large["counts"] == {"operations": _RECORDED, "scope": 0}
    assert len(large["recorded"]) == _RECORDED and large["removed"] == 0
    assert large["changed"]["name"] == "A Large Change" and "changes" not in large["changed"]


def test_recording_one_edit_answers_that_edit_and_not_the_candidate(root: Path, large: dict[str, Any]) -> None:
    kept = model.artifact_create_entity(
        artifact_type="application-component", name="Ledger", dry_run=False, repo_root=str(root),
    )["artifact_id"]
    edit = {"op": "edit_entity", "artifact_id": kept, "field": "name", "value": "Ledger Service"}

    recorded = _write(
        "candidate_record", root, artifact_id=large["candidate"], based_on=large["version"], operations=[edit],
    )

    assert [(one["op"], one["value"]) for one in recorded["recorded"]] == [("edit_entity", "Ledger Service")]
    assert recorded["counts"]["operations"] == _RECORDED + 1 and recorded["removed"] == 0
    assert recorded["changed"] == {} and recorded["version"] != large["version"]
    assert _size(recorded) < _SMALL, _size(recorded)
    assert recorded["version"] == _read("candidate_read", root, artifact_id=large["candidate"], limit=1)["version"]
    assert _operations(root, large["candidate"])[-1] == recorded["recorded"][0]


def test_taking_an_edit_back_is_counted_as_removed(root: Path, large: dict[str, Any]) -> None:
    first = _operations(root, large["candidate"])[0]

    dropped = _write(
        "candidate_record", root, artifact_id=large["candidate"], based_on=large["version"],
        operations=[{"op": "drop", "artifact_id": first["artifact_id"]}],
    )

    assert dropped["recorded"] == [] and dropped["removed"] == 1
    assert dropped["counts"]["operations"] == _RECORDED - 1


def test_a_header_edit_answers_the_fields_it_changed(root: Path, large: dict[str, Any]) -> None:
    edited = _write(
        "candidate_edit", root, artifact_id=large["candidate"], based_on=large["version"],
        patch={"rationale": "Because the parts are planned together."},
    )

    assert edited["changed"] == {"rationale": "Because the parts are planned together."}
    assert edited["recorded"] == [] and edited["removed"] == 0
    assert _size(edited) < _SMALL, _size(edited)


def test_detail_full_answers_the_whole_record(root: Path, large: dict[str, Any]) -> None:
    edited = _write(
        "candidate_edit", root, artifact_id=large["candidate"], based_on=large["version"],
        patch={"rationale": "Stated."}, detail="full",
    )

    assert edited["record"]["rationale"] == "Stated."
    assert edited["record"]["changes"]["operations"] == _operations(root, large["candidate"])


def test_the_read_answers_the_header_whole_and_the_operations_in_pages(root: Path, large: dict[str, Any]) -> None:
    first = _read("candidate_read", root, artifact_id=large["candidate"])

    assert first["record"]["name"] == "A Large Change" and "operations" not in first["record"]["changes"]
    assert first["total"] == _RECORDED and first["next_cursor"] and first["version"] == large["version"]
    names = [one["fields"]["name"] for one in _operations(root, large["candidate"])]
    assert sorted(names) == sorted(f"Planned Part {number}" for number in range(_RECORDED))


def test_an_apply_answers_where_the_operations_stand_and_only_those_to_act_on(
    root: Path, large: dict[str, Any],
) -> None:
    planned = _write("candidate_apply", root, artifact_id=large["candidate"], dry_run=True)

    assert planned["standing_counts"] == {"applies": _RECORDED}
    assert planned["standing"] == [] and not planned.get("refusal")
    assert _size(planned) < _SMALL, _size(planned)
    whole = _write("candidate_apply", root, artifact_id=large["candidate"], dry_run=True, detail="full")
    assert len(whole["standing"]) == _RECORDED and "standing_counts" not in whole


def test_the_standings_are_read_in_pages_on_both_surfaces_and_none_is_lost(root: Path, large: dict[str, Any]) -> None:
    ref = large["candidate"]
    recorded = _operations(root, ref)

    over_mcp = _pages(lambda cursor: _read("candidate_standing", root, artifact_id=ref, cursor=cursor))
    app = build_api_app(candidates.router)
    app.add_middleware(ResponseBudget)
    with TestClient(app) as client:
        def over_http(cursor: str | None) -> dict[str, Any]:
            answered = client.get(f"/api/candidates/{ref}/standing", params={"limit": 40, "cursor": cursor})
            assert answered.status_code == 200, answered.text[:400]
            return dict(answered.json())

        over_rest = _pages(over_http)

    assert [row["operation"]["artifact_id"] for row in over_mcp] == [one["artifact_id"] for one in recorded]
    assert over_rest == over_mcp
