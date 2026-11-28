"""A canvas save's part commands change the diagram's own content, the same over REST and MCP (plan §3.6).

`diagram.part.*` and `diagram.subpart.*` ride in the save's `commands` beside the model commands, are
applied in order to the content the save states (the stored diagram's where it states none), and are
refused with the rule's code: a contradiction by the command that introduces it, a gap by the save's
delta rule, a deletion that waits for the author's choice with the choices it waits for (Q1, Q7).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.diagrams.structure.deletion import (
    ClearReferences,
    KeepArm,
    MoveHeldTo,
    RemoveArms,
    RetargetReferences,
)
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_composition import DiagramReplacement
from src.infrastructure.diagram_part_wire import PartResolution
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_replace_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.stated_operations import replacement_operations
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

DIAGRAM = "ACT@1790000000.OrdrAb.ordering"
_LANES = [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}]


def _repo(root: Path) -> Path:
    repo = root / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    created = mcp.artifact_create_diagram(
        diagram_type="activity", name="Ordering", artifact_id=DIAGRAM, diagram_entities={
            "swimlane": _LANES, "action": [{"id": "a1", "label": "Order"}, {"id": "a2", "label": "Pay"}]},
        diagram_connections=[
            {"id": "a1l", "conn_type": "step-in-lane", "source": "a1", "target": "you"},
            {"id": "a2l", "conn_type": "step-in-lane", "source": "a2", "target": "you"},
            {"id": "f1", "conn_type": "step-flow", "source": "a1", "target": "a2"},
        ], dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    return repo


@pytest.fixture
def sides(tmp_path: Path) -> Iterator[tuple[Path, Path, TestClient]]:
    over_rest, over_mcp = _repo(tmp_path / "rest"), _repo(tmp_path / "mcp")
    s.init_state(ArtifactRepository(shared_artifact_index([over_rest]), scope=UNRESTRICTED), over_rest, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            yield over_rest, over_mcp, client
    finally:
        reset_state_for_test()


def _path(repo: Path) -> Path:
    return next((repo / "diagram-catalog" / "diagrams").rglob("ACT@*.puml"))


def _stored(repo: Path) -> dict[str, Any]:
    return yaml.safe_load(_path(repo).read_text(encoding="utf-8").split("---\n")[1])


def _save(commands: list[dict[str, Any]], *, dry_run: bool = False) -> dict[str, Any]:
    return {"diagram_type": "activity", "name": "Ordering", "entity_ids": [], "connection_ids": [],
            "commands": commands, "dry_run": dry_run}


def _over_rest(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    answer = client.put(f"/api/diagrams/{DIAGRAM}", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _over_mcp(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    return artifact_replace_diagram(
        artifact_id=DIAGRAM, replacement=DiagramReplacement.model_validate(body), repo_root=str(repo),
    )


def _codes(answer: dict[str, Any]) -> list[str]:
    return [issue["code"] for issue in (answer.get("verification") or {}).get("issues", [])
            if issue["severity"] == "error"]


def _content(repo: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    stored = _stored(repo)
    return stored["diagram-entities"], stored["connections"]


_ADD_A_STEP = [{"op": "diagram.part.create", "node": "a3", "kind": "action", "fields": {"label": "Ship"},
                "ends": [{"connection": "step-in-lane", "node": "sys", "link": "a3l"}], "at": {"after": "a2"}},
               {"op": "diagram.part.connect", "link": "f2", "connection": "step-flow", "source": "a2", "target": "a3"}]


def test_a_part_command_writes_the_same_over_rest_and_mcp(sides: tuple[Path, Path, TestClient]) -> None:
    over_rest, over_mcp, client = sides

    assert _over_rest(client, _save(_ADD_A_STEP))["wrote"] is True
    assert _over_mcp(over_mcp, _save(_ADD_A_STEP))["wrote"] is True

    entities, connections = _content(over_rest)
    assert [step["id"] for step in entities["action"]] == ["a1", "a2", "a3"]
    assert {"id": "f2", "conn_type": "step-flow", "source": "a2", "target": "a3"} in connections
    assert _content(over_rest) == _content(over_mcp)


def test_a_save_stating_elements_without_connections_keeps_the_stored_connections(
    sides: tuple[Path, Path, TestClient],
) -> None:
    """The canvas sends a diagram's elements as read; their connections are the stored diagram's."""
    over_rest, _, client = sides
    entities, connections = _content(over_rest)
    rename = [{"op": "diagram.part.edit", "node": "a1", "fields": {"label": "Order goods"}}]

    answer = _over_rest(client, {**_save(rename), "diagram_entities": entities})

    assert answer["wrote"] is True, answer
    after, kept = _content(over_rest)
    assert kept == connections and after["action"][0]["label"] == "Order goods"


def _merging(client: TestClient) -> None:
    """a1 → a2 → m and a3 → m, m → a4: m has two predecessors, so it is in no plain chain."""
    steps = [{"op": "diagram.part.create", "node": node, "kind": "action", "fields": {"label": node},
              "ends": [{"connection": "step-in-lane", "node": "you", "link": f"{node}l"}]}
             for node in ("m", "a3", "a4")]
    flows = [{"op": "diagram.part.connect", "link": link, "connection": "step-flow", "source": source, "target": target}
             for link, source, target in (("f2", "a2", "m"), ("f3", "a3", "m"), ("f4", "m", "a4"))]
    assert _over_rest(client, _save([*steps, *flows]))["wrote"] is True


def test_q6_a_deletion_that_leaves_loose_ends_holds_the_save_until_they_are_connected(
    sides: tuple[Path, Path, TestClient],
) -> None:
    over_rest, _, client = sides
    _merging(client)
    remove = {"op": "diagram.part.remove", "node": "m"}
    reconnect = [{"op": "diagram.part.connect", "link": link, "connection": "step-flow", "source": source,
                  "target": "a4"} for link, source in (("g2", "a2"), ("g3", "a3"))]

    held = _over_rest(client, _save([remove], dry_run=True))
    written = _over_rest(client, _save([remove, *reconnect]))

    issue = held["verification"]["issues"][0]
    assert held["wrote"] is False and issue["code"] == "E447"
    assert set(issue["details"]["subjects"]) == {"a2", "a3", "a4"}
    assert written["wrote"] is True, written
    _, connections = _content(over_rest)
    assert {(c["source"], c["target"]) for c in connections if c["conn_type"] == "step-flow"} == {
        ("a1", "a2"), ("a2", "a4"), ("a3", "a4")}


def test_removing_the_last_step_leaves_nothing_to_join(sides: tuple[Path, Path, TestClient]) -> None:
    over_rest, _, client = sides

    answer = _over_rest(client, _save([{"op": "diagram.part.remove", "node": "a2"}]))

    assert answer["wrote"] is True, answer
    assert [step["id"] for step in _content(over_rest)[0]["action"]] == ["a1"]


def test_a_part_command_is_the_compose_operation() -> None:
    assert replacement_operations(DiagramReplacement.model_validate(_save(_ADD_A_STEP))) == {"diagram.compose"}


def test_a_contradiction_is_refused_by_the_command_that_introduces_it(sides: tuple[Path, Path, TestClient]) -> None:
    over_rest, over_mcp, client = sides
    second_flow = [*_ADD_A_STEP, {"op": "diagram.part.connect", "link": "f3", "connection": "step-flow",
                                  "source": "a1", "target": "a3"}]
    before = _path(over_rest).read_text(encoding="utf-8")

    over_rest_answer = _over_rest(client, _save(second_flow, dry_run=True))
    over_mcp_answer = _over_mcp(over_mcp, _save(second_flow, dry_run=True))

    issue = over_rest_answer["verification"]["issues"][0]
    assert over_rest_answer["wrote"] is False and issue["code"] == "E431"
    assert issue["details"]["command"] == 2 and issue["details"]["op"] == "diagram.part.connect"
    assert _codes(over_mcp_answer) == ["E431"]
    assert _path(over_rest).read_text(encoding="utf-8") == before


def test_a_gap_the_save_leaves_is_refused_by_the_delta_rule(sides: tuple[Path, Path, TestClient]) -> None:
    _, over_mcp, client = sides
    no_lane = [{"op": "diagram.part.create", "node": "a3", "kind": "action", "fields": {"label": "Ship"}}]

    assert _codes(_over_rest(client, _save(no_lane, dry_run=True))) == ["E430"]
    assert _codes(_over_mcp(over_mcp, _save(no_lane, dry_run=True))) == ["E430"]


def test_q1_a_lane_holding_steps_waits_for_where_they_go_then_moves_them(
    sides: tuple[Path, Path, TestClient],
) -> None:
    over_rest, _, client = sides
    remove = {"op": "diagram.part.remove", "node": "you"}

    waiting = _over_rest(client, _save([remove], dry_run=True))
    moved = _over_rest(client, _save([{**remove, "resolution": {"choice": "move-held", "to": "sys"}}]))

    issue = waiting["verification"]["issues"][0]
    assert issue["code"] == "E447" and issue["details"]["choices"] == ["move-held"]
    assert set(issue["details"]["subjects"]) == {"a1", "a2"}
    assert moved["wrote"] is True, moved
    entities, connections = _content(over_rest)
    assert [lane["id"] for lane in entities["swimlane"]] == ["sys"]
    assert {c["target"] for c in connections if c["conn_type"] == "step-in-lane"} == {"sys"}


def test_q6_a_step_in_a_plain_chain_is_joined_and_the_save_says_so(sides: tuple[Path, Path, TestClient]) -> None:
    over_rest, _, client = sides
    assert _over_rest(client, _save(_ADD_A_STEP))["wrote"] is True

    answer = _over_rest(client, _save([{"op": "diagram.part.remove", "node": "a2"}]))

    assert answer["wrote"] is True, answer
    assert any("joins its predecessor to its successor" in warning for warning in answer["warnings"])
    _, connections = _content(over_rest)
    assert [(c["source"], c["target"]) for c in connections if c["conn_type"] == "step-flow"] == [("a1", "a3")]


@pytest.mark.parametrize(
    ("given", "read"),
    [
        pytest.param({"choice": "move-held", "to": "sys"}, MoveHeldTo("sys"), id="q1-move"),
        pytest.param({"choice": "clear-references"}, ClearReferences(), id="q10-clear"),
        pytest.param({"choice": "retarget-references", "to": "amount"}, RetargetReferences("amount"), id="q10-retype"),
        pytest.param({"choice": "keep-arm", "to": "dt"}, KeepArm("dt"), id="q7-keep"),
        pytest.param({"choice": "remove-arms"}, RemoveArms(), id="q7-remove"),
    ],
)
def test_each_answer_a_deletion_waits_for_is_read_into_the_domain_s_own(given: dict[str, str], read: object) -> None:
    assert PartResolution.model_validate(given).resolution() == read


@pytest.mark.parametrize("given", [{"choice": "keep-arm"}, {"choice": "remove-arms", "to": "dt"}])
def test_an_answer_names_a_node_exactly_where_it_needs_one(given: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="node in to"):
        PartResolution.model_validate(given)
