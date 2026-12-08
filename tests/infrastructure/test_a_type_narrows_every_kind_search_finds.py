"""A type named to keyword search narrows every kind it finds, as the artifact listing narrows the kinds it lists.

`artifact_type` narrowed the entities and documents search finds and let every diagram through, while the
listing narrows diagrams by their type. A scratchpad and its notes have no type, as a candidate
architecture has none, and they passed every type filter; a type leaves candidates out. Search now reads
the listing's predicate for each kind that has one, and leaves out every kind that has no type.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from tests.support.api_app import build_api_app

WORD = "Quillwort"
REQUIREMENT = "REQ@1000000921.Quill.quillwort-requirement"
DIAGRAM = "DIA@1000000922.Quill.quillwort-view"
PAD = "SCR@1000000923.Quill.quillwort-pad"
KINDS = ["entities", "diagrams", "scratchpads", "scratchpad-notes"]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("typed-search") / "engagements" / "ENG-QUILL" / "architecture-repository"
    _write(root / "projects" / "p" / "model" / "motivation" / "requirement" / f"{REQUIREMENT}.md", (
        f"---\nartifact-id: {REQUIREMENT}\nartifact-type: requirement\nname: \"{WORD} requirement\"\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## {WORD}\n"
    ))
    _write(root / "diagram-catalog" / "diagrams" / f"{DIAGRAM}.puml", (
        f"---\nartifact-id: {DIAGRAM}\nartifact-type: diagram\ndiagram-type: c4-container\nname: {WORD} view\n"
        "version: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n@startuml\n@enduml\n"
    ))
    _write(root / "scratchpads" / "p" / f"{PAD}.scratchpad.yaml", (
        f"artifact-id: {PAD}\nartifact-type: scratchpad\nname: {WORD} pad\ndescription: Thinking.\n"
        "version: 0.1.0\nstatus: draft\nmeta-ontology: archimate-4\nareas: []\n"
        f"notes:\n- id: n1\n  title: {WORD} note\nlinks: []\nlayout:\n  areas: {{}}\n  notes: {{}}\n"
    ))
    return root


def _repository(root: Path) -> ArtifactRepository:
    return ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED)


def _found(root: Path, surface: str, artifact_type: str | None) -> set[tuple[str, str]]:
    filters: dict[str, Any] = {"include_record_types": KINDS}
    if artifact_type is not None:
        filters["artifact_type"] = artifact_type
    if surface == "REST":
        gui_state.init_state(_repository(root), root, None)
        response = TestClient(build_api_app(connections_router)).get("/api/search", params={"q": WORD, **filters})
        assert response.status_code == 200, response.text
        answer = response.json()
    else:
        tool: Any = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_search_artifacts"].fn  # noqa: SLF001
        answer = tool(WORD, repo_root=str(root), repo_scope="engagement", **filters)
    return {(row["record_type"], row["name"]) for row in answer["items"]}


def _listed_diagrams(root: Path, artifact_type: str) -> set[str]:
    listed = _repository(root).list_artifacts(
        artifact_type=artifact_type, include_entities=False, include_diagrams=True,
    )
    return {summary.name for summary in listed}


SURFACES = ["REST", "MCP"]


@pytest.mark.parametrize("surface", SURFACES)
def test_without_a_type_every_kind_is_found(root: Path, surface: str) -> None:
    assert {record_type for record_type, _name in _found(root, surface, None)} == {
        "entity", "diagram", "scratchpad", "scratchpad-note",
    }


@pytest.mark.parametrize("surface", SURFACES)
def test_an_entity_type_finds_only_the_entities_of_it(root: Path, surface: str) -> None:
    assert _found(root, surface, "requirement") == {("entity", f"{WORD} requirement")}


@pytest.mark.parametrize("artifact_type", ["diagram", "requirement", "c4-container"])
@pytest.mark.parametrize("surface", SURFACES)
def test_a_type_narrows_the_diagrams_search_finds_as_it_narrows_the_listing(
    root: Path, surface: str, artifact_type: str,
) -> None:
    found = {name for record_type, name in _found(root, surface, artifact_type) if record_type == "diagram"}

    assert found == _listed_diagrams(root, artifact_type)


@pytest.mark.parametrize("artifact_type", ["diagram", "requirement", "scratchpad"])
@pytest.mark.parametrize("surface", SURFACES)
def test_a_type_leaves_no_scratchpad_or_note_in(root: Path, surface: str, artifact_type: str) -> None:
    kinds = {record_type for record_type, _name in _found(root, surface, artifact_type)}

    assert not kinds & {"scratchpad", "scratchpad-note"}
