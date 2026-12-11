"""A patch carries what an edit session of the canvas saves: its part commands and where it put things.

The canvas saved a session over a diagram drawn from its own elements by replacing the diagram whole — the
composition it had read restated, with the session's commands and its layout patch. A patch now takes the
layout patch beside the parts (`layout_patch`, `layout_automatic`), over REST and MCP, and writes what that
replacement wrote: the layout reconciled with what the diagram then holds, everything the patch does not name
as stored.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import canonical_entity_key
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import made, repository, sequence
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_CARDS = {"classifier": [
    {"id": "art", "label": "Artifact", "classifier_kind": "class",
     "attributes": [{"id": "a1", "name": "name", "type": {"kind": "primitive", "name": "String"}}]},
    {"id": "doc", "label": "Document", "classifier_kind": "class"},
    {"id": "tag", "label": "Tag", "classifier_kind": "class"},
]}
_LINES = [
    {"id": "g1", "conn_type": "dt-generalization", "source": "doc", "target": "art"},
    {"id": "t1", "conn_type": "dt-association", "source": "doc", "target": "tag", "src_multiplicity": "1",
     "tgt_multiplicity": "*", "tgt_role": "tags"},
]
_A_CARD_MORE = {"op": "diagram.part.create", "node": "ref", "kind": "classifier",
                "fields": {"label": "Reference", "classifier_kind": "class"}}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


@pytest.fixture
def diagram(repo: Path) -> str:
    """Artifact, Document and Tag on a data-type diagram PlantUML arranges."""
    return made(mcp.artifact_create_diagram(
        diagram_type="datatype", name="Persistence", diagram_entities=_CARDS, diagram_connections=_LINES,
        dry_run=False, repo_root=str(repo),
    ))


@pytest.fixture
def client(repo: Path, diagram: str) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _stored(repo: Path) -> dict[str, Any]:
    return dict(parse_diagram_file(next((repo / "diagram-catalog" / "diagrams").rglob("*.puml"))).frontmatter)


def _card(repo: Path, label: str) -> str:
    """A card's id as the diagram stores it, by its label."""
    return next(card["id"] for card in _stored(repo)["diagram-entities"]["classifier"] if card["label"] == label)


def _at(record: str, x: int, y: int, **entry: Any) -> dict[str, Any]:
    return {"elements": {record: {"value": {"x": x, "y": y}, **entry}}}


def _patched(client: TestClient, diagram: str, **body: Any) -> dict[str, Any]:
    answer = client.patch(f"/api/diagrams/{diagram}", json={"dry_run": False, **body})
    assert answer.status_code == 200, answer.text
    assert answer.json()["wrote"] is True, answer.json()["verification"]["issues"]
    return answer.json()


def _without_layout(stored: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in stored.items() if key not in ("layout", "last-updated")}


def test_a_move_alone_stores_the_layout_and_leaves_what_the_diagram_holds(
    client: TestClient, repo: Path, diagram: str,
) -> None:
    before = _stored(repo)
    tag = _card(repo, "Tag")

    _patched(client, diagram, layout_patch=_at(tag, 600, 400))

    after = _stored(repo)
    assert after["layout"]["elements"][canonical_entity_key(tag)] == {"x": 600, "y": 400}
    assert set(after["layout"]["elements"]) == {
        canonical_entity_key(card["id"]) for card in after["diagram-entities"]["classifier"]
    }, "the first move takes the picture over whole"
    assert _without_layout(after) == _without_layout(before)


def test_parts_and_their_places_are_one_write(client: TestClient, repo: Path, diagram: str) -> None:
    tag = _card(repo, "Tag")

    _patched(client, diagram, parts=[_A_CARD_MORE], layout_patch=_at(tag, 600, 400))

    after = _stored(repo)
    assert {card["label"] for card in after["diagram-entities"]["classifier"]} == {
        "Artifact", "Document", "Tag", "Reference"}
    assert after["layout"]["elements"][canonical_entity_key(tag)] == {"x": 600, "y": 400}
    assert canonical_entity_key(_card(repo, "Reference")) in after["layout"]["elements"], "what appeared is placed"
    assert [line["id"] for line in after["connections"]] == ["g1", "t1"]


def test_automatic_layout_sets_the_stored_layout_aside(client: TestClient, repo: Path, diagram: str) -> None:
    _patched(client, diagram, layout_patch=_at(_card(repo, "Tag"), 600, 400))
    assert "layout" in _stored(repo)

    _patched(client, diagram, layout_automatic=True)

    assert not _stored(repo).get("layout")


def test_a_dry_run_writes_nothing(client: TestClient, repo: Path, diagram: str) -> None:
    before = _stored(repo)

    answer = client.patch(f"/api/diagrams/{diagram}", json={
        "parts": [_A_CARD_MORE], "layout_patch": _at(_card(repo, "Tag"), 600, 400), "dry_run": True})

    assert answer.status_code == 200, answer.text
    assert answer.json()["wrote"] is False
    assert _stored(repo) == before


def test_an_entry_based_on_a_place_since_changed_refuses_the_patch(
    client: TestClient, repo: Path, diagram: str,
) -> None:
    tag = _card(repo, "Tag")
    _patched(client, diagram, layout_patch=_at(tag, 600, 400))

    answer = client.patch(f"/api/diagrams/{diagram}", json={
        "parts": [_A_CARD_MORE], "layout_patch": _at(tag, 10, 10, based_on={"x": 1, "y": 1}), "dry_run": False})

    assert answer.status_code == 409, answer.text
    stored = _stored(repo)
    assert stored["layout"]["elements"][canonical_entity_key(tag)] == {"x": 600, "y": 400}
    assert len(stored["diagram-entities"]["classifier"]) == 3, "the parts were not written either"


def test_a_layout_stated_against_a_revision_the_diagram_no_longer_has_is_refused(
    client: TestClient, repo: Path, diagram: str,
) -> None:
    tag = _card(repo, "Tag")
    read = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    _patched(client, diagram, parts=[_A_CARD_MORE])

    answer = client.patch(f"/api/diagrams/{diagram}", json={
        "layout_patch": _at(tag, 600, 400), "base_revision": read, "dry_run": False})

    assert answer.status_code == 409, answer.text
    assert "changed since it was read" in answer.json()["detail"]["message"]
    assert not _stored(repo).get("layout")


def test_a_layout_is_not_stated_with_members_or_bindings(client: TestClient, repo: Path, diagram: str) -> None:
    for delta in ({"remove_binding_ids": ["b1"]}, {"add_entity_ids": ["APP@1.aaaaaa"]}):
        answer = client.patch(f"/api/diagrams/{diagram}", json={
            "layout_patch": _at(_card(repo, "Tag"), 600, 400), "dry_run": False, **delta})

        assert answer.status_code == 400, answer.text
        assert "with parts or alone" in str(answer.json())


def test_a_type_that_is_not_arranged_on_the_canvas_is_refused_naming_those_that_are(
    client: TestClient, repo: Path,
) -> None:
    drawn = sequence(repo, messages=1)

    answer = client.patch(f"/api/diagrams/{drawn}", json={"layout_automatic": True, "dry_run": False})

    assert answer.status_code == 400, answer.text
    refusal = answer.json()["detail"]["message"]
    assert "not arranged on the canvas" in refusal and "datatype" in refusal


def test_mcp_saves_the_same_session(repo: Path, diagram: str) -> None:
    tag = _card(repo, "Tag")

    answer = artifact_patch_diagram(
        artifact_id=diagram, parts=[_A_CARD_MORE],  # type: ignore[list-item]
        layout_patch=LayoutPatch.model_validate(_at(tag, 600, 400)), dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    after = _stored(repo)
    assert after["layout"]["elements"][canonical_entity_key(tag)] == {"x": 600, "y": 400}
    assert "Reference" in {card["label"] for card in after["diagram-entities"]["classifier"]}
