"""One part of a diagram drawn from its own elements is changed by a request naming that part.

`artifact_edit_diagram(diagram_entities=…)` replaces the whole set: changing one message label of a sequence
diagram meant resending every lifeline, message and connection, and a dry run naming the one message showed
the rest deleted. A patch carries the canvas's part commands instead, applied to the stored content by the
domain's one application of them, so the kinds, the rules and the refusals are the diagram type's.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import errors, made, repository, sequence, stored, stored_text
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_MESSAGES = 30
_RELABEL: dict[str, Any] = {
    "parts": [{"op": "diagram.part.edit", "node": "m17", "fields": {"label": "charge the card"}}]}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


def _activity(repo: Path) -> str:
    return made(mcp.artifact_create_diagram(
        diagram_type="activity", name="Ordering", diagram_entities={
            "swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
            "action": [{"id": "a1", "label": "Order"}, {"id": "a2", "label": "Pay"}]},
        diagram_connections=[
            {"id": "a1l", "conn_type": "step-in-lane", "source": "a1", "target": "you"},
            {"id": "a2l", "conn_type": "step-in-lane", "source": "a2", "target": "you"},
            {"id": "f1", "conn_type": "step-flow", "source": "a1", "target": "a2"},
        ], dry_run=False, repo_root=str(repo),
    ))


def _body(repo: Path, diagram: str) -> str:
    return stored_text(repo, diagram).split("---\n")[2]


def test_one_message_label_changes_and_every_other_line_stays(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    before = stored_text(repo, diagram).splitlines()

    answer = artifact_patch_diagram(artifact_id=diagram, **_RELABEL, dry_run=False, repo_root=str(repo))

    assert answer["wrote"] is True, answer
    after = stored_text(repo, diagram).splitlines()
    assert len(after) == len(before)
    changed = [(old, new) for old, new in zip(before, after, strict=True) if old != new]
    assert all(
        "call number 17" in old and "charge the card" in new or old.startswith("last-updated:")
        for old, new in changed
    ), changed
    assert sum("charge the card" in new for _, new in changed) == 2  # the element, and the body's arrow
    # The request is a few lines; the set it stands in for is every element and connection.
    whole = stored(repo, diagram)
    restated = {"diagram_entities": whole["diagram-entities"], "diagram_connections": whole["connections"]}
    assert len(json.dumps(_RELABEL)) < 120 < len(json.dumps(restated)) / 40


def test_a_dry_run_of_one_label_shows_nothing_else_leaving(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    before = stored_text(repo, diagram)

    answer = artifact_patch_diagram(artifact_id=diagram, **_RELABEL, repo_root=str(repo))

    assert answer["wrote"] is False and errors(answer) == [], answer
    assert stored_text(repo, diagram) == before
    removed = [line for line in str(answer.get("diff") or answer.get("content")).splitlines()
               if line.startswith("-") and not line.startswith("---")]
    assert removed and all("call number 17" in line or "last-updated" in line for line in removed), removed


def test_a_step_is_added_to_an_activity_diagram(repo: Path) -> None:
    diagram = _activity(repo)

    answer = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.create", "node": "a3", "kind": "action", "fields": {"label": "Ship"},
         "ends": [{"connection": "step-in-lane", "node": "sys", "link": "a3l"}], "at": {"after": "a2"}},
        {"op": "diagram.part.connect", "link": "f2", "connection": "step-flow", "source": "a2", "target": "a3"},
    ])

    assert answer["wrote"] is True, answer
    content = stored(repo, diagram)
    assert [step["id"] for step in content["diagram-entities"]["action"]] == ["a1", "a2", "a3"]
    assert content["diagram-entities"]["swimlane"] == [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}]
    assert {"id": "f2", "conn_type": "step-flow", "source": "a2", "target": "a3"} in content["connections"]
    assert "a3 Ship]];" in _body(repo, diagram)


def test_a_note_and_a_fragment_are_added_then_one_text_is_changed(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    added = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.create", "node": "n1", "kind": "note",
         "fields": {"text": "idempotent", "lifeline_ids": ["l1"], "after_message_id": "m4"}},
        {"op": "diagram.part.create", "node": "g1", "kind": "grouping", "fields": {
            "kind": "opt", "label": "when paid",
            "operands": [{"guard": "paid", "start_message_id": "m8", "end_message_id": "m9"}]}},
    ])
    assert added["wrote"] is True, added
    messages = stored(repo, diagram)["diagram-entities"]["message"]

    answer = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.edit", "node": "n1", "fields": {"text": "safe to repeat"}}])

    assert answer["wrote"] is True, answer
    entities = stored(repo, diagram)["diagram-entities"]
    assert entities["note"] == [
        {"id": "n1", "text": "safe to repeat", "lifeline_ids": ["l1"], "after_message_id": "m4"}]
    assert entities["grouping"][0]["label"] == "when paid" and entities["message"] == messages
    body = _body(repo, diagram)
    assert "safe to repeat" in body and "idempotent" not in body and "opt" in body


def test_a_part_the_diagram_does_not_hold_is_refused_by_its_id(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    before = stored_text(repo, diagram)

    answer = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.edit", "node": "m99", "fields": {"label": "nothing"}}])

    assert answer["wrote"] is False and stored_text(repo, diagram) == before
    (refusal,) = errors(answer)
    assert "m99" in refusal["message"] and refusal["details"]["command"] == 0


def test_a_part_referring_to_one_the_diagram_does_not_hold_is_refused_with_both_ids(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    before = stored_text(repo, diagram)

    answer = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.create", "node": "n1", "kind": "note",
         "fields": {"text": "lost", "lifeline_ids": ["l1"], "after_message_id": "m99"}}])

    assert answer["wrote"] is False and stored_text(repo, diagram) == before
    said = " ".join(issue["message"] for issue in errors(answer))
    assert "m99" in said and "n1" in said, answer


def test_removing_a_lane_that_holds_steps_is_refused_naming_them_and_the_choices(repo: Path) -> None:
    diagram = _activity(repo)
    before = stored_text(repo, diagram)

    answer = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.remove", "node": "you"}])

    assert answer["wrote"] is False and stored_text(repo, diagram) == before
    (refusal,) = errors(answer)
    assert {"a1", "a2"} <= set(refusal["details"]["subjects"]), refusal
    assert "move-held" in refusal["details"]["choices"]

    moved = artifact_patch_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), parts=[
        {"op": "diagram.part.remove", "node": "you", "resolution": {"choice": "move-held", "to": "sys"}}])

    assert moved["wrote"] is True, moved
    content = stored(repo, diagram)
    assert content["diagram-entities"]["swimlane"] == [{"id": "sys", "label": "System"}]
    lanes = {(link["source"], link["target"]) for link in content["connections"] if link["conn_type"] == "step-in-lane"}
    assert lanes == {("a1", "sys"), ("a2", "sys")}


def test_a_removed_lifeline_takes_its_messages_as_the_type_declares_and_the_answer_names_them(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)

    answer = artifact_patch_diagram(artifact_id=diagram, repo_root=str(repo), parts=[
        {"op": "diagram.part.remove", "node": "l3"}])

    assert answer["wrote"] is False and errors(answer) == [], answer
    said = " ".join(answer["warnings"])
    assert "removes" in said and "m2" in said and "m3" in said, answer["warnings"]


def test_a_part_patched_over_rest_is_written_as_the_tool_writes_it(tmp_path: Path) -> None:
    over_rest, over_mcp = repository(tmp_path / "rest"), repository(tmp_path / "mcp")
    rest_diagram, mcp_diagram = sequence(over_rest, messages=_MESSAGES), sequence(over_mcp, messages=_MESSAGES)
    s.init_state(ArtifactRepository(shared_artifact_index([over_rest]), scope=UNRESTRICTED), over_rest, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            answer = client.patch(f"/api/diagrams/{rest_diagram}", json={**_RELABEL, "dry_run": False})
    finally:
        reset_state_for_test()
    assert answer.status_code == 200, answer.text
    assert answer.json()["wrote"] is True and answer.json()["removed_connection_ids"] == []
    assert artifact_patch_diagram(artifact_id=mcp_diagram, **_RELABEL, dry_run=False, repo_root=str(over_mcp))["wrote"]

    rest, tool = stored(over_rest, rest_diagram), stored(over_mcp, mcp_diagram)
    assert rest["diagram-entities"]["message"] == tool["diagram-entities"]["message"]
    assert rest["diagram-entities"]["message"][17]["label"] == "charge the card"
    assert rest["connections"] == tool["connections"]
