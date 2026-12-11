"""An operation the write would refuse is refused when it is recorded, in the write's own words.

A candidate recorded relations the ontology forbids and a property the attribute schema refuses; its
author met each refusal only on applying it. Both are known at record time: the types of a relation's
ends, read with the candidate's own creates laid over the model, and the schema of a property's element
type.

Over REST and MCP alike, since both record through one service. What is already recorded is not judged
again by a later record: a candidate holding an unwritable operation is corrected one edit at a time.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_entity_id
from src.domain.repository.shipped_defaults import shipped_schemata
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidate_wire import AddConnectionEdit
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.mcp.artifact_mcp import candidate_tools as mcp
from src.infrastructure.rest.routers import candidate_target_state, candidates, state
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test
from tests.support.unwritable_candidates import rewrite_stored_operations

_SERVES = "archimate-serving"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for shipped in shipped_schemata():
        (repo / shipped.location).parent.mkdir(parents=True, exist_ok=True)
        (repo / shipped.location).write_text(shipped.text, encoding="utf-8")
    return repo


@pytest.fixture
def client(root: Path) -> Iterator[TestClient]:
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        with TestClient(build_api_app(candidates.router, candidate_target_state.router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _entity(root: Path, artifact_type: str, name: str) -> str:
    made = model.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(root))
    assert made["wrote"], made
    return str(made["artifact_id"])


@pytest.fixture
def scene(root: Path, client: TestClient) -> dict[str, str]:
    created = client.post("/api/candidates", json={"record": {"name": "Ledger gets a port"}}).json()
    return {
        "ledger": _entity(root, "application-component", "Ledger"),
        "post": _entity(root, "function", "Post an entry"),
        "close": _entity(root, "function", "Close a period"),
        "candidate": str(created["record"]["id"]), "version": str(created["version"]),
    }


def _record(client: TestClient, scene: dict[str, str], *operations: dict[str, Any]) -> Any:
    return client.post(
        f"/api/candidates/{scene['candidate']}/operations",
        json={"based_on": scene["version"], "operations": list(operations)},
    )


def _port() -> dict[str, Any]:
    return {"op": "create_entity", "artifact_id": generate_entity_id("AIF", "Ledger port"),
            "fields": {"artifact_type": "application-interface", "name": "Ledger port", "group": "uncategorized"}}


def test_a_relation_the_ontology_forbids_is_refused_when_recorded(client: TestClient, scene: dict[str, str]) -> None:
    refused = _record(client, scene, {
        "op": "add_connection", "source_entity": scene["post"], "connection_type": _SERVES,
        "target_entity": scene["close"],
    })

    assert refused.status_code == 422, refused.text
    message = refused.json()["detail"]["message"]
    assert message.startswith("add_connection ") and "'function' to 'function'" in message
    assert "Permitted alternatives:" in message
    assert client.get(f"/api/candidates/{scene['candidate']}").json()["version"] == scene["version"]


def test_an_end_the_candidate_creates_is_judged_by_the_type_it_is_created_as(
    client: TestClient, scene: dict[str, str],
) -> None:
    port = _port()
    serving = {"op": "add_connection", "source_entity": port["artifact_id"], "connection_type": _SERVES,
               "target_entity": scene["ledger"]}

    refused = _record(client, scene, port, serving)
    recorded = _record(client, scene, port, {**serving, "connection_type": "archimate-association"})

    assert refused.status_code == 422, refused.text
    assert "'application-interface' to 'application-component'" in refused.json()["detail"]["message"]
    assert recorded.status_code == 200, recorded.text


def test_a_property_the_attribute_schema_refuses_is_refused_when_recorded(
    client: TestClient, scene: dict[str, str],
) -> None:
    journal = {"op": "create_entity", "fields": {
        "artifact_type": "application-component", "name": "Journal", "group": "uncategorized",
        "properties": {"Source Repository": "https://example.org/ledger.git", "Source Paths": 7},
    }}

    refused = _record(client, scene, journal)
    on_an_edit = _record(client, scene, {
        "op": "edit_entity", "artifact_id": scene["ledger"], "field": "properties", "key": "Source Paths", "value": 7,
    })

    for answer in (refused, on_an_edit):
        assert answer.status_code == 422, answer.text
        assert "E042" in answer.json()["detail"]["message"] and "Source Paths" in answer.json()["detail"]["message"]
    assert on_an_edit.json()["detail"]["message"].startswith("edit_entity ")


def test_every_refusal_of_one_record_is_stated_and_nothing_of_it_is_recorded(
    client: TestClient, scene: dict[str, str],
) -> None:
    port = _port()
    refused = _record(
        client, scene, port,
        {"op": "add_connection", "source_entity": port["artifact_id"], "connection_type": _SERVES,
         "target_entity": scene["ledger"]},
        {"op": "add_connection", "source_entity": scene["post"], "connection_type": _SERVES,
         "target_entity": scene["close"]},
    )

    assert refused.status_code == 422, refused.text
    lines = refused.json()["detail"]["message"].splitlines()
    assert len(lines) == 2 and all(line.startswith("add_connection ") for line in lines), lines
    assert client.get(f"/api/candidates/{scene['candidate']}").json()["record"]["changes"]["operations"] == []


def test_the_mcp_tool_refuses_the_same(root: Path, client: TestClient, scene: dict[str, str]) -> None:
    forbidden = AddConnectionEdit(
        op="add_connection", source_entity=scene["post"], connection_type=_SERVES, target_entity=scene["close"],
    )

    with pytest.raises(ValueError, match="'function' to 'function'"):
        mcp.candidate_record(scene["candidate"], scene["version"], [forbidden], repo_root=str(root))


def test_an_operation_recorded_before_does_not_stop_the_next_record(
    root: Path, client: TestClient, scene: dict[str, str],
) -> None:
    """A candidate may hold an unwritable operation: one a release before this rule recorded, or a hand edit.

    Its dry run reports that operation. A record that does not touch it is not refused for it, or the
    candidate could only be corrected in one call that fixes everything.
    """
    recorded = _record(client, scene, {
        "op": "add_connection", "source_entity": scene["post"], "connection_type": "archimate-flow",
        "target_entity": scene["close"],
    })
    assert recorded.status_code == 200, recorded.text
    rewrite_stored_operations(
        root, scene["candidate"], lambda operations: operations[0].update(connection_type=_SERVES),
    )
    version = client.get(f"/api/candidates/{scene['candidate']}").json()["version"]

    after = client.post(f"/api/candidates/{scene['candidate']}/operations", json={"based_on": version, "operations": [
        {"op": "edit_entity", "artifact_id": scene["ledger"], "field": "name", "value": "Ledger service"},
    ]})

    assert after.status_code == 200, after.text
    preview = client.post(f"/api/candidates/{scene['candidate']}/apply", json={}).json()
    assert "'function' to 'function'" in preview["refusal"]
