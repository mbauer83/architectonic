"""A candidate stacked on one that stands in the model as a target state is applied as a target state too.

A decided design is held as a target state, and what a stress analysis adds to it is a candidate stacked
on it. That pair could never reach the model: both ways of applying the upper one answered "read on top
of …, which is not integrated", and nothing integrates a candidate held as a target state short of making
it the baseline.

The rule: a candidate is written over what the model holds of the candidates beneath it. Directly, onto
the baseline, only when each is integrated. As a target state, when each is integrated or is itself a
target state — and then its target state is written beside its parent's: the parent's "(target)" copy of
an element is what it changes, and what the parent added is the draft the model already holds. The pair
moves into the baseline from the bottom up, and leaves one state.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_entity_id
from src.domain.artifact_id import stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as model
from src.infrastructure.mcp.artifact_mcp import candidate_tools as mcp
from src.infrastructure.rest.routers import candidate_target_state, candidates, state
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test

_REALIZES, _SERVES, _TRACES, _HOLDS = (
    "archimate-realization", "archimate-serving", "archimate-association", "archimate-aggregation",
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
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


def _candidate(client: TestClient, name: str, *intents: dict[str, Any], parent: str | None = None) -> str:
    header = {"name": name} | ({"parent": parent} if parent else {})
    created = client.post("/api/candidates", json={"record": header}).json()
    ref, version = created["record"]["id"], created["version"]
    recorded = client.post(f"/api/candidates/{ref}/operations", json={"based_on": version, "operations": intents})
    assert recorded.status_code == 200, recorded.text
    return str(ref)


def _entities(root: Path) -> dict[str, Any]:
    return {stable_id(e.artifact_id): e for e in shared_artifact_index([root]).list_entities()}


def _connections(root: Path) -> set[tuple[str, str, str]]:
    return {
        (stable_id(c.source), c.conn_type, stable_id(c.target))
        for c in shared_artifact_index([root]).list_connections()
    }


def _post(client: TestClient, ref: str, action: str, *, dry_run: bool = False) -> Any:
    return client.post(f"/api/candidates/{ref}/{action}", json={"dry_run": dry_run})


@pytest.fixture
def pair(root: Path, client: TestClient) -> dict[str, str]:
    """A design held as a target state, and an adaptation stacked on it."""
    ledger = _entity(root, "application-component", "Ledger")
    new_rule = generate_entity_id("REQ", "New rule")
    design = _candidate(
        client, "Ledger realizes the rule",
        {"op": "create_entity", "artifact_id": new_rule,
         "fields": {"artifact_type": "requirement", "name": "New rule", "group": "uncategorized"}},
        {"op": "edit_entity", "artifact_id": ledger, "field": "name", "value": "Ledger service"},
        {"op": "add_connection", "source_entity": ledger, "connection_type": _REALIZES, "target_entity": new_rule},
    )
    held = _post(client, design, "apply-as-target-state")
    assert held.status_code == 200, held.text
    archive = generate_entity_id("APP", "Archive")
    adaptation = _candidate(
        client, "Entries are archived",
        {"op": "create_entity", "artifact_id": archive,
         "fields": {"artifact_type": "application-component", "name": "Archive", "group": "uncategorized"}},
        {"op": "add_connection", "source_entity": archive, "connection_type": _SERVES, "target_entity": ledger},
        {"op": "edit_entity", "artifact_id": ledger, "field": "summary", "value": "Keeps and archives entries."},
        parent=design,
    )
    return {
        "ledger": stable_id(ledger), "new_rule": stable_id(new_rule), "archive": stable_id(archive),
        "design": design, "adaptation": adaptation,
        "ledger_target": stable_id(held.json()["target_state"]["copies"][stable_id(ledger)]),
    }


def test_onto_the_baseline_it_is_refused_with_the_two_ways_forward(client: TestClient, pair: dict[str, str]) -> None:
    refused = _post(client, pair["adaptation"], "apply")

    assert refused.status_code == 409, refused.text
    message = refused.json()["detail"]["message"]
    assert "target state" in message
    assert "candidate_apply_as_target_state" in message and "candidate_move_into_baseline" in message


def test_as_a_target_state_it_is_written_beside_its_parents(
    root: Path, client: TestClient, pair: dict[str, str],
) -> None:
    preview = _post(client, pair["adaptation"], "apply-as-target-state", dry_run=True)
    assert preview.status_code == 200 and "refusal" not in preview.json(), preview.text

    applied = _post(client, pair["adaptation"], "apply-as-target-state")

    assert applied.status_code == 200 and applied.json()["applied"] is True, applied.text
    ids = applied.json()["target_state"]
    # Recorded by the original, as any target state's copy is: the parent's copy is where it stands meanwhile.
    own_copy = stable_id(ids["copies"][pair["ledger"]])
    entities, joined = _entities(root), _connections(root)
    assert entities[pair["ledger"]].name == "Ledger"  # the baseline is as it was
    assert entities[pair["ledger_target"]].name == "Ledger service (target)"  # and so is the parent's target
    assert entities[own_copy].name == "Ledger service (target) (target)"
    assert "archives entries" in entities[own_copy].content_text
    assert (own_copy, _TRACES, pair["ledger_target"]) in joined  # traced to what it changes: the parent's copy
    assert (own_copy, _REALIZES, pair["new_rule"]) in joined  # with the relations the parent's copy has
    assert (pair["archive"], _SERVES, own_copy) in joined
    assert (stable_id(ids["baseline"]), _HOLDS, pair["ledger_target"]) in joined
    assert {(stable_id(ids["target"]), _HOLDS, own_copy), (stable_id(ids["target"]), _HOLDS, pair["archive"])} <= joined
    record = client.get(f"/api/candidates/{pair['adaptation']}").json()["record"]
    assert record["state"] == "candidate" and record["target-state"]["gap"] == ids["gap"]


def test_the_pair_moves_into_the_baseline_from_the_bottom_up_and_leaves_one_state(
    root: Path, client: TestClient, pair: dict[str, str],
) -> None:
    ids = _post(client, pair["adaptation"], "apply-as-target-state").json()["target_state"]

    early = _post(client, pair["adaptation"], "move-into-baseline")
    assert early.status_code == 409 and "not integrated" in early.text, early.text
    lower = _post(client, pair["design"], "move-into-baseline")
    assert lower.status_code == 200 and lower.json()["integrated"] is True, lower.text
    upper = _post(client, pair["adaptation"], "move-into-baseline")
    assert upper.status_code == 200 and upper.json()["integrated"] is True, upper.text

    entities, joined = _entities(root), _connections(root)
    assert entities[pair["ledger"]].name == "Ledger service"
    assert "archives entries" in entities[pair["ledger"]].content_text
    assert {(pair["ledger"], _REALIZES, pair["new_rule"]), (pair["archive"], _SERVES, pair["ledger"])} <= joined
    left = {pair["ledger"], pair["new_rule"], pair["archive"]}
    assert set(entities) == left, {entity.name for key, entity in entities.items() if key not in left}
    assert stable_id(ids["gap"]) not in entities


def test_the_parents_target_state_is_not_withdrawn_from_under_it(client: TestClient, pair: dict[str, str]) -> None:
    assert _post(client, pair["adaptation"], "apply-as-target-state").status_code == 200

    refused = _post(client, pair["design"], "withdraw-target-state")

    assert refused.status_code == 409, refused.text


def test_a_parent_that_is_neither_integrated_nor_a_target_state_still_refuses(
    root: Path, client: TestClient, pair: dict[str, str],
) -> None:
    drafted = _candidate(
        client, "On a draft",
        {"op": "edit_entity", "artifact_id": pair["ledger"], "field": "summary", "value": "Drafted."},
        parent=_candidate(
            client, "A draft",
            {"op": "edit_entity", "artifact_id": pair["ledger"], "field": "status", "value": "active"},
        ),
    )

    for refused in (_post(client, drafted, "apply-as-target-state"), _post(client, drafted, "apply")):
        assert refused.status_code == 409 and "not integrated" in refused.text, refused.text


def test_the_mcp_tools_apply_the_pair_the_same(root: Path, client: TestClient, pair: dict[str, str]) -> None:
    applied = mcp.candidate_apply_as_target_state(pair["adaptation"], dry_run=False, repo_root=str(root))

    assert applied["applied"] is True and stable_id(pair["ledger"]) in applied["target_state"]["copies"]
