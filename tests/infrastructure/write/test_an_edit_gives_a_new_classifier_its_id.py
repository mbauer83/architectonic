"""An edit gives a classifier it introduces under a temporary id its proper workspace id.

Creation always did: the new diagram's workspace ids are allocated before anything that is stored is
computed from them. The edit allocated them *after* the stored entities and connections had been taken
from the caller's payload, so only the bindings saw the allocated ids — and the refusal that follows
read the payload's temporary id and refused the edit as malformed (E335-fmt). A classifier added to an
existing data-type diagram, from the canvas or through MCP, could not be saved.

Both transports are driven, because both reach the same edit by different routes: MCP calls it with the
caller's `diagram_entities`; the REST replacement renders the composition first and hands the edit that
rendered body as well, so a composition is identified before it is drawn — or the body would draw the
classifier under an alias formed from the temporary id while the frontmatter names the allocated one.
The REST create renders a composition the same way and is held to the same.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rest_state import reset_state_for_test

_TEMPORARY_ID = "new-classifier-1"


def _classifier(identifier: str, label: str) -> dict[str, object]:
    return {"id": identifier, "label": label, "kind": "entity", "classifier_kind": "class"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _created(repo: Path) -> tuple[str, Path, dict[str, Any]]:
    """A data-type diagram with one classifier, whose id creation allocated."""
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    created = mcp.artifact_create_diagram(
        diagram_type="datatype", name="Orders", diagram_entities={"classifier": [_classifier("draft", "Order")]},
        dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"], created
    path = repo / created["path"]
    return created["artifact_id"], path, parse_frontmatter(path.read_text(encoding="utf-8"))


def _stored_classifiers(path: Path) -> list[dict[str, Any]]:
    return parse_frontmatter(path.read_text(encoding="utf-8"))["diagram-entities"]["classifier"]


def _assert_nothing_stored_names_the_temporary_id(path: Path) -> None:
    """Neither the frontmatter nor the body: the body draws a classifier under an alias formed from its id."""
    text = path.read_text(encoding="utf-8")
    assert _TEMPORARY_ID not in text and _TEMPORARY_ID.replace("-", "_") not in text, text


def _assert_the_new_classifier_was_given_its_id(path: Path, kept_id: str) -> None:
    stored = _stored_classifiers(path)
    assert [c["label"] for c in stored] == ["Order", "Line"]
    assert stored[0]["id"] == kept_id
    assert stored[1]["id"].startswith("CLF@"), stored[1]
    _assert_nothing_stored_names_the_temporary_id(path)


def test_an_mcp_edit_allocates_the_id_of_a_classifier_it_adds(repo: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    artifact_id, path, frontmatter = _created(repo)
    kept_id = frontmatter["diagram-entities"]["classifier"][0]["id"]
    entities = {"classifier": [*frontmatter["diagram-entities"]["classifier"], _classifier(_TEMPORARY_ID, "Line")]}

    edited = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, diagram_entities=entities, dry_run=False, repo_root=str(repo),
    )

    assert edited["wrote"], edited["verification"]
    _assert_the_new_classifier_was_given_its_id(path, kept_id)


def test_a_connection_to_the_new_classifier_follows_it_to_its_id(repo: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    artifact_id, path, frontmatter = _created(repo)
    kept_id = frontmatter["diagram-entities"]["classifier"][0]["id"]
    entities = {"classifier": [*frontmatter["diagram-entities"]["classifier"], _classifier(_TEMPORARY_ID, "Line")]}
    association = {"source": kept_id, "target": _TEMPORARY_ID, "conn_type": "dt-composition"}

    edited = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, diagram_entities=entities, diagram_connections=[association],
        dry_run=False, repo_root=str(repo),
    )

    assert edited["wrote"], edited["verification"]
    allocated = _stored_classifiers(path)[1]["id"]
    stored_connections = parse_frontmatter(path.read_text(encoding="utf-8"))["connections"]
    assert [(c["source"], c["target"]) for c in stored_connections] == [(kept_id, allocated)]


@pytest.fixture
def client(repo: Path) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def test_a_canvas_save_allocates_the_id_of_a_classifier_it_adds(repo: Path, client: TestClient) -> None:
    artifact_id, path, frontmatter = _created(repo)
    s.clear_caches(path)
    kept_id = frontmatter["diagram-entities"]["classifier"][0]["id"]
    entities = {"classifier": [*frontmatter["diagram-entities"]["classifier"], _classifier(_TEMPORARY_ID, "Line")]}

    saved = client.put(f"/api/diagrams/{artifact_id}", json={
        "diagram_type": "datatype", "name": "Orders", "entity_ids": [], "connection_ids": [],
        "diagram_entities": entities, "dry_run": False,
    })

    assert saved.status_code == 200, saved.text
    assert saved.json()["wrote"], saved.json()["verification"]
    _assert_the_new_classifier_was_given_its_id(path, kept_id)


def test_an_edit_keeps_a_committed_id_the_grammar_would_not_allocate(repo: Path) -> None:
    """A classifier stored before ids were allocated keeps the id it has: other diagrams refer to it.

    The refusal already exempts the ids the diagram holds; allocation exempts the same ones, or an edit
    would rename a stored classifier out from under every reference to it.
    """
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    artifact_id, path, _ = _created(repo)
    text = path.read_text(encoding="utf-8")
    stored_id = _stored_classifiers(path)[0]["id"]
    path.write_text(text.replace(stored_id, "order"), encoding="utf-8")
    entities = {"classifier": [_classifier("order", "Order"), _classifier(_TEMPORARY_ID, "Line")]}

    edited = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, diagram_entities=entities, dry_run=False, repo_root=str(repo),
    )

    assert edited["wrote"], edited["verification"]
    _assert_the_new_classifier_was_given_its_id(path, "order")


def test_a_created_composition_draws_its_classifier_under_the_allocated_id(repo: Path, client: TestClient) -> None:
    created = client.post("/api/diagrams", json={
        "diagram_type": "datatype", "name": "Orders", "entity_ids": [], "connection_ids": [],
        "diagram_entities": {"classifier": [_classifier(_TEMPORARY_ID, "Order")]}, "dry_run": False,
    })

    assert created.status_code == 201, created.text
    assert created.json()["wrote"], created.json()["verification"]
    path = repo / created.json()["path"]
    assert _stored_classifiers(path)[0]["id"].startswith("CLF@")
    _assert_nothing_stored_names_the_temporary_id(path)


def test_a_canvas_save_keeps_a_committed_id_the_grammar_would_not_allocate(repo: Path, client: TestClient) -> None:
    """The composition is identified before it is drawn, against the same stored ids the edit keeps."""
    artifact_id, path, _ = _created(repo)
    stored_id = _stored_classifiers(path)[0]["id"]
    path.write_text(path.read_text(encoding="utf-8").replace(stored_id, "order"), encoding="utf-8")
    s.clear_caches(path)
    entities = {"classifier": [_classifier("order", "Order"), _classifier(_TEMPORARY_ID, "Line")]}

    saved = client.put(f"/api/diagrams/{artifact_id}", json={
        "diagram_type": "datatype", "name": "Orders", "entity_ids": [], "connection_ids": [],
        "diagram_entities": entities, "dry_run": False,
    })

    assert saved.status_code == 200, saved.text
    assert saved.json()["wrote"], saved.json()["verification"]
    _assert_the_new_classifier_was_given_its_id(path, "order")
    # Drawn under the kept id's alias too, not under one allocated for it that the frontmatter does not hold.
    assert 'class "Order" as _order ' in path.read_text(encoding="utf-8")
