"""A canvas session asks the server to judge the steps it might take next, before one is chosen (AC-17).

Re-pointing an arm, or connecting a step, to a target that would make a returning flow the drawing cannot express is a
W049. The module rules are not mirrored in the GUI (CC-B7), so the canvas cannot dim such a target by itself: it names
each candidate step, with a key, in the one `parts/preview` call, and the answer judges each on top of the session as
Save would — refused, or the findings it would add. Nothing a candidate does is kept: the session's own content and
findings are what they were.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

DIAGRAM = "ACT@1790000000.ActJdg.candidates"
_LANES = {"a": "you", "d": "you", "x": "you", "y": "sys", "z": "sys", "w": "sys"}
_EDGES = [("step-flow", "a", "d"), ("step-then", "d", "x"), ("step-else", "d", "y"), ("step-flow", "x", "z"),
          ("step-flow", "y", "z"), ("step-flow", "z", "w")]


def _repo(root: Path) -> Path:
    repo = root / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    edges = [("step-in-lane", one, lane) for one, lane in _LANES.items()] + _EDGES
    created = mcp.artifact_create_diagram(
        diagram_type="activity", name="Candidates", artifact_id=DIAGRAM, diagram_entities={
            "swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
            "action": [{"id": one, "label": one.upper()} for one in ("a", "x", "y", "z", "w")],
            "decision": [{"id": "d", "condition": "ok", "then_label": "yes", "else_label": "no"}]},
        diagram_connections=[{"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source,
                              "target": target} for kind, source, target in edges],
        dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    return repo


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    repo = _repo(tmp_path)
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield test_client
    finally:
        reset_state_for_test()


def _back_to(target: str) -> dict[str, Any]:
    return {"key": target, "commands": [
        {"op": "diagram.part.connect", "link": f"w-{target}", "connection": "step-flow", "source": "w",
         "target": target}]}


_RENAME = {"key": "rename", "commands": [{"op": "diagram.part.edit", "node": "a", "fields": {"label": "Ask"}}]}
_UNKNOWN = {"key": "nowhere", "commands": [
    {"op": "diagram.part.connect", "link": "w-q", "connection": "step-flow", "source": "w", "target": "q"}]}


def _preview(test_client: TestClient, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    answer = test_client.post(f"/api/diagrams/{DIAGRAM}/parts/preview",
                              json={"commands": [], "candidates": candidates})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_target_making_a_loop_the_drawing_cannot_express_is_judged_w049(client: TestClient) -> None:
    judged = {one["key"]: one for one in _preview(client, [_back_to("d"), _RENAME])["judged"]}

    assert [one["code"] for one in judged["d"]["findings"]] == ["W049"]
    assert judged["d"]["refused"] is False
    assert judged["rename"] == {"key": "rename", "refused": False, "findings": []}


def test_each_candidate_is_answered_under_its_key_in_the_order_asked(client: TestClient) -> None:
    answer = _preview(client, [_RENAME, _UNKNOWN, _back_to("z")])

    assert [one["key"] for one in answer["judged"]] == ["rename", "nowhere", "z"]
    assert answer["judged"][1]["refused"] is True


def test_a_candidate_is_judged_and_never_kept(client: TestClient) -> None:
    answer = _preview(client, [_back_to("d")])

    assert answer["findings"] == []
    assert not any(one["source"] == "w" and one["target"] == "d"
                   for one in answer["diagram_entities"]["_connections"])


def test_a_session_asking_nothing_is_answered_nothing(client: TestClient) -> None:
    assert _preview(client, [])["judged"] == []
