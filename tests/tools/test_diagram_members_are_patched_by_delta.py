"""A model element is added to or taken off a diagram by naming it, without restating the diagram's lists.

Adding three requirements and one system software to an ArchiMate diagram meant resending its 38 entity ids
and 54 connection ids to `artifact_edit_diagram`, which states the whole set. `artifact_patch_diagram` and
`PATCH /api/diagrams/{id}` state the delta, over one application (`diagram_patch.patch_diagram`); the body
is drawn again by the membership edit, and a removed element takes its relations and its place in the boxes.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_patch import DiagramPatchRefused
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import entity, made, repository, stored, stored_text
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


@pytest.fixture
def client(repo: Path) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


@pytest.fixture
def layered(repo: Path) -> dict[str, str]:
    """Billing serves Ledger serves Archive, drawn with a box round each of the last two; Audit is not drawn."""
    ids = {name: entity(repo, "application-component", name) for name in ("Billing", "Ledger", "Archive", "Audit")}
    for source, target in (("Billing", "Ledger"), ("Ledger", "Archive"), ("Audit", "Ledger")):
        ids[f"{source}>{target}"] = made(mcp.artifact_add_connection(
            source_entity=ids[source], connection_type="archimate-serving", target_entity=ids[target],
            dry_run=False, repo_root=str(repo),
        ))
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Billing and ledger",
        entity_ids=[ids["Billing"], ids["Ledger"], ids["Archive"]], dry_run=False, repo_root=str(repo),
        authored_groupings=[{"label": "Books", "entity-ids": [ids["Ledger"]]},
                            {"label": "Cold", "entity-ids": [ids["Archive"]]}],
    ))
    return ids


def _body(repo: Path, diagram: str) -> str:
    return stored_text(repo, diagram).split("---\n")[2]


def test_an_element_and_its_relation_are_added_without_restating_the_lists(repo: Path, layered: dict[str, str]) -> None:
    before = stored(repo, layered["diagram"])

    answer = artifact_patch_diagram(
        artifact_id=layered["diagram"], add_entity_ids=[layered["Audit"]],
        add_connection_ids=[layered["Audit>Ledger"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    after = stored(repo, layered["diagram"])
    assert after["entity-ids-used"] == [*before["entity-ids-used"], layered["Audit"]]
    assert after["connection-ids-used"] == [*before["connection-ids-used"], layered["Audit>Ledger"]]
    assert after["authored-groupings"] == before["authored-groupings"]
    assert "Audit" in _body(repo, layered["diagram"])


def test_a_removed_element_takes_its_relations_and_its_box(repo: Path, layered: dict[str, str]) -> None:
    answer = artifact_patch_diagram(
        artifact_id=layered["diagram"], remove_entity_ids=[layered["Archive"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert answer["removed_connection_ids"] == [layered["Ledger>Archive"]]
    after = stored(repo, layered["diagram"])
    assert after["entity-ids-used"] == [layered["Billing"], layered["Ledger"]]
    assert after["connection-ids-used"] == [layered["Billing>Ledger"]]
    assert [box["label"] for box in after["authored-groupings"]] == ["Books"]
    assert "Archive" not in _body(repo, layered["diagram"])


def test_a_dry_run_answers_what_would_leave_and_writes_nothing(repo: Path, layered: dict[str, str]) -> None:
    before = stored_text(repo, layered["diagram"])

    answer = artifact_patch_diagram(
        artifact_id=layered["diagram"], remove_entity_ids=[layered["Archive"]], repo_root=str(repo))

    assert answer["wrote"] is False and answer["removed_connection_ids"] == [layered["Ledger>Archive"]]
    assert stored_text(repo, layered["diagram"]) == before


def test_a_member_the_diagram_does_not_draw_or_the_model_does_not_hold_is_refused(
    repo: Path, layered: dict[str, str],
) -> None:
    before = stored_text(repo, layered["diagram"])

    with pytest.raises(DiagramPatchRefused, match=layered["Audit"].split(".")[1]):
        artifact_patch_diagram(artifact_id=layered["diagram"], remove_entity_ids=[layered["Audit"]],
                               dry_run=False, repo_root=str(repo))
    with pytest.raises(DiagramPatchRefused, match="APP@1.nothing"):
        artifact_patch_diagram(artifact_id=layered["diagram"], add_entity_ids=["APP@1.nothing"],
                               dry_run=False, repo_root=str(repo))
    with pytest.raises(DiagramPatchRefused, match="both ends"):
        artifact_patch_diagram(artifact_id=layered["diagram"], add_connection_ids=[layered["Audit>Ledger"]],
                               dry_run=False, repo_root=str(repo))

    assert stored_text(repo, layered["diagram"]) == before


def test_a_member_is_removed_over_rest_and_a_second_removal_is_refused(
    repo: Path, layered: dict[str, str], client: TestClient,
) -> None:
    address = f"/api/diagrams/{layered['diagram']}"

    answer = client.patch(address, json={"remove_entity_ids": [layered["Archive"]], "dry_run": False})

    assert answer.status_code == 200, answer.text
    assert answer.json()["removed_connection_ids"] == [layered["Ledger>Archive"]]
    assert stored(repo, layered["diagram"])["entity-ids-used"] == [layered["Billing"], layered["Ledger"]]

    refused = client.patch(address, json={"remove_entity_ids": [layered["Archive"]], "dry_run": False})
    assert refused.status_code == 400 and layered["Archive"] in refused.text


def test_a_patch_that_states_nothing_is_refused(repo: Path, layered: dict[str, str]) -> None:
    with pytest.raises(DiagramPatchRefused, match="nothing to change"):
        artifact_patch_diagram(artifact_id=layered["diagram"], dry_run=False, repo_root=str(repo))


def test_a_diagram_that_draws_its_own_elements_is_told_what_changes_it(repo: Path) -> None:
    diagram = made(mcp.artifact_create_diagram(
        diagram_type="activity", name="Ordering", diagram_entities={
            "swimlane": [{"id": "you", "label": "You"}], "action": [{"id": "a1", "label": "Order"}]},
        diagram_connections=[{"id": "a1l", "conn_type": "step-in-lane", "source": "a1", "target": "you"}],
        dry_run=False, repo_root=str(repo),
    ))
    ledger = entity(repo, "application-component", "Ledger")

    with pytest.raises(DiagramPatchRefused, match="draws its own elements"):
        artifact_patch_diagram(artifact_id=diagram, add_entity_ids=[ledger], dry_run=False, repo_root=str(repo))
