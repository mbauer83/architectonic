"""An element taken off a diagram by a patch takes with it everything the diagram states about its drawings.

An ArchiMate diagram's `diagram-entities` states things about the instances of the model elements it draws:
a further drawing of one (`occurrence`), and a label and an icon per instance (`display_labels`,
`display_icons`), an instance being the element's base drawing or one of its further drawings. A membership
delta removed the element from the lists, the relations and the boxes and left all of that: the further
drawing kept its `represents` binding, so the diagram went on naming an element it no longer drew, and a box
kept a member that was not on the picture. The reconcile that owns what a removal takes off the record
(`diagram_recorded_entities`) now takes these too — one test per kind of entry the map permits for an element.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram, artifact_query_diagram_layout
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import entity, errors, made, repository, stored
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><rect width="8" height="8" fill="{fill}"/></svg>'


def _upload(name: str, fill: str) -> dict[str, str]:
    content = _SVG.replace(b"{fill}", fill.encode())
    return {"name": name, "content_base64": base64.b64encode(content).decode(), "source_format": "svg"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = repository(tmp_path)
    generate_static_includes(root)
    return root


@pytest.fixture
def books(repo: Path) -> dict[str, str]:
    """Ledger and Archive, each drawn twice, labelled and given an icon per drawing, each pair in a box."""
    ids = {name: entity(repo, "application-component", name) for name in ("Ledger", "Archive")}
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Books", entity_ids=[ids["Ledger"], ids["Archive"]],
        diagram_entities={
            "occurrence": [{"id": "archive-again", "backing_entity_id": ids["Archive"]},
                           {"id": "ledger-again", "backing_entity_id": ids["Ledger"]}],
            "display_labels": {ids["Archive"]: "Cold store", "archive-again": "Cold copy",
                               ids["Ledger"]: "Hot store", "ledger-again": "Hot copy"},
            "icons": {"box": _upload("Box", "#ff6600"), "book": _upload("Book", "#0066ff")},
            "display_icons": {ids["Archive"]: "local:box", "archive-again": {"icon": "local:box", "style": "badge"},
                              ids["Ledger"]: "local:book", "ledger-again": "local:book"},
        },
        authored_groupings=[{"label": "Cold", "entity-ids": [ids["Archive"], "archive-again"]},
                            {"label": "Hot", "entity-ids": [ids["Ledger"], "ledger-again"]}],
        dry_run=False, repo_root=str(repo),
    ))
    return ids


def _statements(frontmatter: dict[str, Any], key: str) -> Any:
    return (frontmatter.get("diagram-entities") or {}).get(key) or {}


def _further_drawings(frontmatter: dict[str, Any]) -> list[str]:
    return [item["id"] for item in _statements(frontmatter, "occurrence") or []]


def _bound_elements(frontmatter: dict[str, Any]) -> list[str]:
    return [binding["target"]["entity_id"] for binding in frontmatter.get("bindings") or []]


def _box_members(frontmatter: dict[str, Any]) -> list[str]:
    return [member for box in frontmatter.get("authored-groupings") or [] for member in box["entity-ids"]]


#: Each kind of entry the map permits for an element, by what reads it off the stored diagram: the instances
#: or elements it names, where the removed element and its further drawing must no longer be.
_KINDS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a further drawing of it": _further_drawings,
    "the binding of a further drawing to it": _bound_elements,
    "the label of its base drawing and of a further one": lambda fm: list(_statements(fm, "display_labels")),
    "the icon of its base drawing and of a further one": lambda fm: list(_statements(fm, "display_icons")),
    "an icon of the diagram's own that only its drawings showed": lambda fm: [
        f"icon:{key}" for key in _statements(fm, "icons")],
    "a further drawing's place in a box": _box_members,
}


@pytest.mark.parametrize("kind", list(_KINDS))
def test_what_the_diagram_states_of_a_removed_element_goes_with_it(
    repo: Path, books: dict[str, str], kind: str,
) -> None:
    named = _KINDS[kind]
    before = named(stored(repo, books["diagram"]))
    of_the_archive = {books["Archive"], "archive-again", "icon:box"}
    assert of_the_archive & set(before), f"the fixture states {kind}"

    answer = artifact_patch_diagram(
        artifact_id=books["diagram"], remove_entity_ids=[books["Archive"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert not errors(answer)
    after = named(stored(repo, books["diagram"]))
    assert not of_the_archive & set(after)
    assert after == [one for one in before if one not in of_the_archive], "what is stated of the other stays"


def test_the_answer_names_the_further_drawing_and_the_box_that_went(repo: Path, books: dict[str, str]) -> None:
    answer = artifact_patch_diagram(
        artifact_id=books["diagram"], remove_entity_ids=[books["Archive"]], dry_run=False, repo_root=str(repo),
    )

    said = " ".join(answer["warnings"])
    assert "archive-again" in said
    assert "'Cold'" in said
    assert [box["label"] for box in stored(repo, books["diagram"])["authored-groupings"]] == ["Hot"]


def test_a_place_stated_for_a_removed_element_leaves_the_layout(repo: Path, books: dict[str, str]) -> None:
    rows = artifact_query_diagram_layout(books["diagram"], repo_root=str(repo))["items"]
    elements = {row["label"]: row for row in rows if row["part"] == "element"}
    placed = {
        elements[label]["key"]: {"value": {"x": 40 + 300 * index, "y": 60, "w": 220, "h": 90}, "based_on": None}
        for index, label in enumerate(("Cold store", "Cold copy", "Hot store", "Hot copy"))
    }
    arranged = artifact_arrange_diagram(
        artifact_id=books["diagram"], patch=LayoutPatch.model_validate({"elements": placed}), dry_run=False,
        repo_root=str(repo),
    )
    assert arranged["wrote"] is True, arranged
    cold = {elements["Cold store"]["key"], elements["Cold copy"]["key"]}
    assert cold <= set(stored(repo, books["diagram"])["layout"]["elements"])

    answer = artifact_patch_diagram(
        artifact_id=books["diagram"], remove_entity_ids=[books["Archive"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert not errors(answer)
    kept = set(stored(repo, books["diagram"])["layout"]["elements"])
    assert not cold & kept
    assert kept == {elements["Hot store"]["key"], elements["Hot copy"]["key"]}


@pytest.fixture
def client(repo: Path, books: dict[str, str]) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def test_the_rest_patch_removes_them_too_and_a_dry_run_shows_it(
    repo: Path, books: dict[str, str], client: TestClient,
) -> None:
    removal = {"remove_entity_ids": [books["Archive"]]}

    tried = client.patch(f"/api/diagrams/{books['diagram']}", json={**removal, "dry_run": True})
    assert tried.status_code == 200, tried.text
    assert "archive-again" not in tried.json()["content"]
    assert "archive-again" in _further_drawings(stored(repo, books["diagram"]))

    written = client.patch(f"/api/diagrams/{books['diagram']}", json={**removal, "dry_run": False})

    assert written.status_code == 200, written.text
    after = stored(repo, books["diagram"])
    assert _further_drawings(after) == ["ledger-again"]
    assert _bound_elements(after) == [books["Ledger"]]


def test_removing_a_binding_in_the_same_patch_keeps_the_removal_whole(repo: Path, books: dict[str, str]) -> None:
    """Bindings and members stated together: the further drawing's binding goes with it, and the one named."""
    before = stored(repo, books["diagram"])
    of_the_ledger = next(b["id"] for b in before["bindings"] if b["target"]["entity_id"] == books["Ledger"])

    answer = artifact_patch_diagram(
        artifact_id=books["diagram"], remove_entity_ids=[books["Archive"]],
        set_bindings=[{**next(b for b in before["bindings"] if b["id"] == of_the_ledger)}],
        dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert _bound_elements(stored(repo, books["diagram"])) == [books["Ledger"]]
