"""Integrating candidates (S4) over REST and MCP alike: a dry run lists the conflicts still standing with the
actions each permits; resolutions settle them in order; the integration is stored as a new draft on the parent
the candidates share, and nothing reaches the model."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from shutil import copyfile
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.change_sets.candidate_architecture import TargetState
from src.application.change_sets.candidate_recorded_form import dump_candidate
from src.domain.artifact_id import stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.candidate_wire import IntegrationResolution
from src.infrastructure.candidates.repository import CandidateArchitectureStore
from src.infrastructure.mcp.artifact_mcp import candidate_tools as mcp
from src.infrastructure.rest.routers import candidates, state
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import repository_in

_SOURCE = Path(__file__).resolve().parents[2] / "engagements/ENG-ARCH-REPO/architecture-repository"
_SERVICE = "SRV@1712870400.Uv9Wx9.repository-promotion-service"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    root = repository_in(tmp_path)
    original = next(_SOURCE.rglob(f"{_SERVICE}.md"))
    target = root / original.relative_to(_SOURCE)
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(original, target)
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        with TestClient(build_api_app(candidates.router)) as served:
            served.root = root  # type: ignore[attr-defined]
            yield served
    finally:
        reset_state_for_test()


def _renaming(client: TestClient, parent: str, name: str) -> str:
    made = client.post("/api/candidates", json={
        "record": {"name": f"Adaptation: {name}", "parent": parent},
        "operations": [{"op": "edit_entity", "artifact_id": _SERVICE, "field": "name", "value": name}],
    })
    assert made.status_code == 200, made.text
    return str(made.json()["record"]["id"])


@pytest.fixture
def adaptations(client: TestClient) -> tuple[str, str, str]:
    naive = client.post("/api/candidates", json={"record": {"name": "Naive", "scope": [_SERVICE]}})
    assert naive.status_code == 200, naive.text
    parent = str(naive.json()["record"]["id"])
    return parent, _renaming(client, parent, "Promotion Queue Service"), _renaming(client, parent, "Promotion Gate")


def test_a_dry_run_lists_each_conflict_with_the_actions_it_permits_and_writes_nothing(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    _parent, ours, theirs = adaptations
    before = client.get("/api/candidates").json()["items"]

    planned = client.post("/api/candidate-integrations", json={"candidates": [ours, theirs], "name": "Integration"})

    assert planned.status_code == 200, planned.text
    (conflict,) = planned.json()["conflicts"]
    assert (conflict["kind"], conflict["actions"]) == ("same-key", ["take", "drop", "merge"])
    assert {party["set_id"] for party in conflict["parties"]} == {ours, theirs}
    assert "integration" not in planned.json()
    assert client.get("/api/candidates").json()["items"] == before


def test_integrating_while_a_conflict_stands_is_refused(client: TestClient, adaptations: tuple[str, str, str]) -> None:
    _parent, ours, theirs = adaptations

    refused = client.post("/api/candidate-integrations", json={
        "candidates": [ours, theirs], "name": "Integration", "dry_run": False,
    })

    assert refused.status_code == 409, refused.text
    assert "1 conflict still stands" in refused.text


def test_a_resolved_integration_is_a_new_draft_on_the_shared_parent(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    parent, ours, theirs = adaptations
    subject = client.post("/api/candidate-integrations", json={
        "candidates": [ours, theirs], "name": "Integration",
    }).json()["conflicts"][0]["subject"]

    made = client.post("/api/candidate-integrations", json={
        "candidates": [ours, theirs], "name": "Integration", "dry_run": False,
        "resolutions": [{"kind": "same-key", "subject": subject, "action": "merge", "value": "Promotion Gate Queue"}],
    })

    assert made.status_code == 200, made.text
    record = made.json()["integration"]["record"]
    assert (record["state"], record["parent"], record["name"]) == ("draft", parent, "Integration")
    (operation,) = record["changes"]["operations"]
    assert (stable_id(operation["artifact_id"]), operation["value"]) == (stable_id(_SERVICE), "Promotion Gate Queue")
    for chosen in (ours, theirs):
        assert client.get(f"/api/candidates/{chosen}").json()["record"]["state"] == "draft"
    root: Path = client.root  # type: ignore[attr-defined]
    assert "Promotion Gate Queue" not in next(root.rglob(f"{_SERVICE}.md")).read_text(encoding="utf-8")


def test_an_agent_integrates_through_mcp_as_the_page_does(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    root = str(client.root)  # type: ignore[attr-defined]
    _parent, ours, theirs = adaptations
    over_rest = client.post("/api/candidate-integrations", json={"candidates": [ours, theirs], "name": "By hand"})
    subject = over_rest.json()["conflicts"][0]["subject"]

    assert mcp.candidate_integrate([ours, theirs], "By hand", repo_root=root) == over_rest.json()
    made = mcp.candidate_integrate(
        [ours, theirs], "By an agent", dry_run=False, repo_root=root,
        resolutions=[IntegrationResolution(kind="same-key", subject=subject, action="take", party=theirs)],
    )

    assert made["integration"]["record"]["changes"]["operations"][0]["value"] == "Promotion Gate"


def _integrated(client: TestClient, chosen: list[str], name: str, *, value: str, dry_run: bool = False) -> Any:
    subject = client.post("/api/candidate-integrations", json={
        "candidates": chosen, "name": name,
    }).json()["conflicts"][0]["subject"]
    return client.post("/api/candidate-integrations", json={
        "candidates": chosen, "name": name, "dry_run": dry_run,
        "resolutions": [{"kind": "same-key", "subject": subject, "action": "merge", "value": value}],
    })


def test_an_integration_records_the_candidates_it_integrates(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    _parent, ours, theirs = adaptations

    made = _integrated(client, [ours, theirs], "Integration", value="Promotion Gate Queue")

    assert made.json()["integration"]["record"]["integrates"] == [ours, theirs]
    assert made.json()["supersedes"] == []


def test_a_second_integration_supersedes_the_first_and_says_so(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    _parent, ours, theirs = adaptations
    first = _integrated(client, [ours, theirs], "Integration", value="Promotion Gate Queue").json()["integration"]

    planned = _integrated(client, [ours, theirs], "Integration again", value="Promotion Gate", dry_run=True)
    assert planned.json()["supersedes"] == [first["record"]["id"]]
    assert client.get(f"/api/candidates/{first['record']['id']}").json()["record"]["state"] == "draft"

    second = _integrated(client, [ours, theirs], "Integration again", value="Promotion Gate")

    assert second.status_code == 200, second.text
    assert second.json()["supersedes"] == [first["record"]["id"]]
    assert client.get(f"/api/candidates/{first['record']['id']}").json()["record"]["state"] == "superseded"
    standing = [
        one["name"] for one in client.get("/api/candidates").json()["items"]
        if one["state"] not in ("superseded", "rejected") and one["name"].startswith("Integration")
    ]
    assert standing == ["Integration again"]


def test_an_integration_of_other_candidates_is_left_standing(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    parent, ours, theirs = adaptations
    third = _renaming(client, parent, "Promotion Desk")
    first = _integrated(client, [ours, theirs], "Integration", value="Promotion Gate Queue").json()["integration"]

    beside = _integrated(client, [ours, third], "Another pairing", value="Promotion Desk Queue")

    assert beside.status_code == 200 and beside.json()["supersedes"] == [], beside.text
    assert client.get(f"/api/candidates/{first['record']['id']}").json()["record"]["state"] == "draft"


def test_a_first_integration_held_as_a_target_state_refuses_the_second(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    _parent, ours, theirs = adaptations
    root: Path = client.root  # type: ignore[attr-defined]
    first = _integrated(client, [ours, theirs], "Integration", value="Promotion Gate Queue").json()["integration"]
    # Stored as an apply as a target state leaves it, without the model a real one needs.
    store = CandidateArchitectureStore(root)
    stood = replace(
        store.require(first["record"]["id"]), state="candidate",
        target_state=TargetState("PLT@1.aaaaaa.baseline", "PLT@1.bbbbbb.target", "ASS@1.cccccc.gap"),
    )
    store.path(stood.id).write_text(dump_candidate(stood), encoding="utf-8")
    before = client.get("/api/candidates").json()["items"]

    refused = _integrated(client, [ours, theirs], "Integration again", value="Promotion Gate")

    assert refused.status_code == 409, refused.text
    assert first["record"]["id"] in refused.text and "target state" in refused.text
    assert client.get("/api/candidates").json()["items"] == before


def test_an_agent_supersedes_through_mcp_as_the_page_does(
    client: TestClient, adaptations: tuple[str, str, str],
) -> None:
    root = str(client.root)  # type: ignore[attr-defined]
    _parent, ours, theirs = adaptations
    first = _integrated(client, [ours, theirs], "Integration", value="Promotion Gate Queue").json()["integration"]
    subject = client.post("/api/candidate-integrations", json={
        "candidates": [ours, theirs], "name": "x",
    }).json()["conflicts"][0]["subject"]

    made = mcp.candidate_integrate(
        [ours, theirs], "By an agent", dry_run=False, repo_root=root,
        resolutions=[IntegrationResolution(kind="same-key", subject=subject, action="take", party=theirs)],
    )

    assert made["supersedes"] == [first["record"]["id"]]
    assert made["integration"]["record"]["integrates"] == [ours, theirs]
