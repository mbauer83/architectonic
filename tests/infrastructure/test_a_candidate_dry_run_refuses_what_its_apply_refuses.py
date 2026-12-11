"""A candidate's dry run refuses what its apply refuses, and names every refusal at once.

A dry run of applying a candidate as a target state answered every operation "applies" and no refusal;
the apply was then refused four times, one reason per call, each visible only after the one before it
was fixed: two relations the ontology forbids and a property the attribute schema refuses. What a
person approved was not what could be written.

The candidate here carries three such operations. Each way of applying it — directly and as a target
state, over REST and MCP — must refuse the dry run with the reasons the apply gives, all of them.
"""

import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_entity_id
from src.domain.repository.shipped_defaults import shipped_schemata
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidates.repository import CandidateConflict
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.mcp.artifact_mcp import candidate_tools as mcp
from src.infrastructure.rest.routers import candidate_target_state, candidates, state
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test
from tests.support.unwritable_candidates import rewrite_stored_operations

_SERVES = "archimate-serving"
_MINTED = re.compile(r"@\d+\.[A-Za-z0-9_-]+?\.")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    # With the shipped attribute schemata, as a created repository has: they declare what a property takes.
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
def unwritable(root: Path, client: TestClient) -> str:
    """A candidate that reads cleanly against the model and that the write path refuses three times over."""
    ledger = _entity(root, "application-component", "Ledger")
    posting = _entity(root, "function", "Post an entry")
    closing = _entity(root, "function", "Close a period")
    port = generate_entity_id("AIF", "Ledger port")
    created = client.post("/api/candidates", json={"record": {"name": "Ledger gets a port"}}).json()
    ref, version = created["record"]["id"], created["version"]
    recorded = client.post(f"/api/candidates/{ref}/operations", json={"based_on": version, "operations": [
        {"op": "create_entity", "artifact_id": port,
         "fields": {"artifact_type": "application-interface", "name": "Ledger port", "group": "uncategorized"}},
        {"op": "add_connection", "source_entity": port, "connection_type": "archimate-association",
         "target_entity": ledger},
        {"op": "add_connection", "source_entity": posting, "connection_type": "archimate-flow",
         "target_entity": closing},
        {"op": "create_entity", "artifact_id": generate_entity_id("APP", "Journal"),
         "fields": {"artifact_type": "application-component", "name": "Journal", "group": "uncategorized",
                    "properties": {"Source Repository": "https://example.org/ledger.git",
                                   "Source Paths": ["src/journal"]}}},
    ]})
    assert recorded.status_code == 200, recorded.text

    def made_unwritable(operations: list[dict[str, Any]]) -> None:
        for operation in operations:
            if operation["op"] == "add_connection":
                operation["connection_type"] = _SERVES
            elif "properties" in operation["fields"]:
                operation["fields"]["properties"]["Source Paths"] = 7

    # Recording refuses each of these, so they are written as a hand edit of the stored record writes them.
    rewrite_stored_operations(root, str(ref), made_unwritable)
    return str(ref)


#: What each refusal says, in the refusing rule's words: the two relations and the property.
_REASONS = ("'application-interface' to 'application-component'", "'function' to 'function'", "Source Paths")


def _over_rest(path: str) -> Callable[[TestClient, Path, str, bool], tuple[bool, str]]:
    def run(client: TestClient, _root: Path, ref: str, dry_run: bool) -> tuple[bool, str]:
        answer = client.post(f"/api/candidates/{ref}/{path}", json={"dry_run": dry_run})
        if answer.status_code == 409:
            return True, str(answer.json()["detail"]["message"])
        assert answer.status_code == 200, answer.text
        return bool(answer.json().get("refusal")), str(answer.json().get("refusal") or "")
    return run


def _over_mcp(tool: Callable[..., dict[str, Any]]) -> Callable[[TestClient, Path, str, bool], tuple[bool, str]]:
    def run(_client: TestClient, root: Path, ref: str, dry_run: bool) -> tuple[bool, str]:
        try:
            answer = tool(ref, dry_run=dry_run, repo_root=str(root))
        except CandidateConflict as refused:
            return True, str(refused)
        return bool(answer.get("refusal")), str(answer.get("refusal") or "")
    return run


@pytest.mark.parametrize("run", [
    pytest.param(_over_rest("apply"), id="rest-apply"),
    pytest.param(_over_rest("apply-as-target-state"), id="rest-apply-as-target-state"),
    pytest.param(_over_mcp(mcp.candidate_apply), id="mcp-apply"),
    pytest.param(_over_mcp(mcp.candidate_apply_as_target_state), id="mcp-apply-as-target-state"),
])
def test_the_dry_run_states_every_reason_the_apply_is_refused_for(
    root: Path, client: TestClient, unwritable: str,
    run: Callable[[TestClient, Path, str, bool], tuple[bool, str]],
) -> None:
    previewed, preview = run(client, root, unwritable, True)
    refused, reasons = run(client, root, unwritable, False)

    assert refused, "the fixture is meant to be refused by the write path"
    assert previewed, "the dry run answered that the candidate applies, and the apply refused it"
    for reason in _REASONS:
        assert reason in reasons, (reason, reasons)
        assert reason in preview, (reason, preview)
    # A target state mints the ids of its copies at each planning, so the two name them differently.
    assert _MINTED.sub("@", preview) == _MINTED.sub("@", reasons)


def test_a_refused_apply_leaves_no_target_state_on_the_candidate(
    root: Path, client: TestClient, unwritable: str,
) -> None:
    refused = client.post(f"/api/candidates/{unwritable}/apply-as-target-state", json={"dry_run": False})

    assert refused.status_code == 409, refused.text
    record = client.get(f"/api/candidates/{unwritable}").json()["record"]
    assert record.get("target_state") is None and record["state"] == "draft"
    assert not [e for e in shared_artifact_index([root]).list_entities() if e.name == "Ledger port"]


def test_each_reason_stands_on_its_own_line_and_names_what_it_refused(
    client: TestClient, unwritable: str,
) -> None:
    preview = client.post(f"/api/candidates/{unwritable}/apply-as-target-state", json={}).json()["refusal"]

    lines = str(preview).splitlines()
    assert len(lines) == len(_REASONS), lines
    relations = [line for line in lines if line.startswith("add_connection ")]
    assert len(relations) == 2 and all("@" in line.split(":")[0] for line in relations), lines
    assert any("E042" in line and "Source Paths" in line for line in lines), lines
