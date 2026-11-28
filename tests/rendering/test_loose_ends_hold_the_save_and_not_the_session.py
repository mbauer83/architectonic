"""A deletion that leaves loose ends is a step the session may take; only Save waits for them to be reconnected (AC-26).

Deleting a step that is not in a plain chain (Q6) leaves the steps around it without a way on or in. The canvas
shows those as numbered red stubs, says how many there are and disables Save until each is connected again — so
`parts/preview` answers the content with its `loose_ends`, and only the save refuses while any is left. A later
command of the same session that connects a loose end again takes it off the list.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.diagram_types.activity import module as activity
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_part_save import with_parts_applied
from src.infrastructure.diagram_part_wire import ConnectPartsCommand, RemovePartCommand
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.write.artifact_write.types import WriteResult
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

DIAGRAM = "ACT@1790000000.ActLse.loose-ends"
_EDGES = [("step-flow", "a", "d"), ("step-then", "d", "x"), ("step-else", "d", "y"), ("step-flow", "x", "z"),
          ("step-flow", "y", "z"), ("step-flow", "z", "w")]


def _repo(root: Path) -> Path:
    repo = root / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    steps = ("a", "x", "y", "z", "w")
    edges = [("step-in-lane", one, "you") for one in (*steps, "d")] + _EDGES
    connections: list[dict[str, object]] = [
        {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target}
        for kind, source, target in edges]
    created = mcp.artifact_create_diagram(
        diagram_type="activity", name="Loose ends", artifact_id=DIAGRAM, diagram_entities={
            "swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
            "action": [{"id": one, "label": one.upper()} for one in steps],
            "decision": [{"id": "d", "condition": "ok", "then_label": "yes", "else_label": "no"}]},
        diagram_connections=connections, dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    return repo


@pytest.fixture
def client(tmp_path: Path) -> Iterator[tuple[Path, TestClient]]:
    repo = _repo(tmp_path)
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield repo, test_client
    finally:
        reset_state_for_test()


_REMOVE_Z = {"op": "diagram.part.remove", "node": "z"}
_RECONNECT = [{"op": "diagram.part.connect", "link": "x-w", "connection": "step-flow", "source": "x", "target": "w"},
              {"op": "diagram.part.connect", "link": "y-w", "connection": "step-flow", "source": "y", "target": "w"}]


def _preview(test_client: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    answer = test_client.post(f"/api/diagrams/{DIAGRAM}/parts/preview", json={"commands": commands})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_session_takes_the_deletion_and_is_told_its_loose_ends(client: tuple[Path, TestClient]) -> None:
    answer = _preview(client[1], [_REMOVE_Z])

    assert answer["refusal"] is None
    assert "z" not in {one["id"] for one in answer["diagram_entities"]["action"]}
    assert {"x", "y"} <= set(answer["loose_ends"])


def test_reconnecting_them_later_in_the_session_takes_them_off(client: tuple[Path, TestClient]) -> None:
    answer = _preview(client[1], [_REMOVE_Z, *_RECONNECT])

    assert answer["refusal"] is None and answer["loose_ends"] == []


def _saved(repo: Path, commands: list[dict[str, Any]]) -> object:
    path = next((repo / "diagram-catalog" / "diagrams").rglob("ACT@*.puml"))
    wires = [(RemovePartCommand if one["op"] == "diagram.part.remove" else ConnectPartsCommand).model_validate(one)
             for one in commands]
    diagrams = SimpleNamespace(find_diagram_type=lambda _name: activity)
    return with_parts_applied(
        DIAGRAM, "activity", wires, None, repo=SimpleNamespace(get_diagram=lambda _id: SimpleNamespace(path=path)),
        catalogs=SimpleNamespace(diagram_types=diagrams),  # type: ignore[arg-type]
    )


def test_the_save_refuses_while_a_loose_end_is_left_and_takes_it_once_reconnected(
    client: tuple[Path, TestClient],
) -> None:
    refused = _saved(client[0], [_REMOVE_Z])
    taken = _saved(client[0], [_REMOVE_Z, *_RECONNECT])

    assert isinstance(refused, WriteResult) and refused.wrote is False
    assert "unconnected" in refused.verification["issues"][0]["message"]  # type: ignore[index]
    assert not isinstance(taken, WriteResult)
