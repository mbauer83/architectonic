"""An entity leaves a diagram by a restated member list, a replaced composition or a sync: by each,
everything the diagram states of its drawings leaves with it.

Only the membership delta of a patch took these along (`test_a_removed_member_takes_what_the_diagram_states_of_it`).
A member list restated without the entity, a composition replaced without it and a reconcile against a model
that had lost it each left its further drawing, the binding of that drawing, its labels, its icons and its
places in the diagram's boxes: the diagram went on stating drawings of an entity it no longer held, and was
answered valid. One owner now says what leaves (`diagram_recorded_entities.without_the_drawings_of`), and a
verifier rule (W390) reports a diagram that still states one.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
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


@pytest.fixture
def client(repo: Path, books: dict[str, str]) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _statements(frontmatter: dict[str, Any], key: str) -> Any:
    return (frontmatter.get("diagram-entities") or {}).get(key) or {}


#: Each kind of entry a diagram states of an element's drawings, by what reads the instances or elements it
#: names off the stored diagram.
_KINDS: dict[str, Callable[[dict[str, Any]], list[str]]] = {
    "a further drawing of it": lambda fm: [item["id"] for item in _statements(fm, "occurrence") or []],
    "the binding of a further drawing to it": lambda fm: [
        binding["target"]["entity_id"] for binding in fm.get("bindings") or []],
    "the label of its base drawing and of a further one": lambda fm: list(_statements(fm, "display_labels")),
    "the icon of its base drawing and of a further one": lambda fm: list(_statements(fm, "display_icons")),
    "an icon of the diagram's own that only its drawings showed": lambda fm: [
        f"icon:{key}" for key in _statements(fm, "icons")],
    "its drawings' places in a box": lambda fm: [
        member for box in fm.get("authored-groupings") or [] for member in box["entity-ids"]],
}


def _by_a_restated_member_list(repo: Path, books: dict[str, str], _client: TestClient) -> dict[str, Any]:
    return mcp.artifact_edit_diagram(
        artifact_id=books["diagram"], entity_ids=[books["Ledger"]], dry_run=False, repo_root=str(repo),
    )


def _by_a_replaced_composition(repo: Path, books: dict[str, str], client: TestClient) -> dict[str, Any]:
    answered = client.put(f"/api/diagrams/{books['diagram']}", json={
        "diagram_type": "archimate-application", "name": "Books", "entity_ids": [books["Ledger"]],
        "connection_ids": [], "dry_run": False,
    })
    assert answered.status_code == 200, answered.text
    return answered.json()


def _gone_from_the_model(repo: Path, books: dict[str, str]) -> None:
    """The Archive's file removed behind the product's back, as a pull or a merge removes one."""
    (file,) = list(repo.rglob(f"{books['Archive'].split('.')[0]}.{books['Archive'].split('.')[1]}*.md"))
    file.unlink()
    shared_artifact_index([repo]).refresh()


def _by_a_sync_after_the_model_lost_it(repo: Path, books: dict[str, str], _client: TestClient) -> dict[str, Any]:
    _gone_from_the_model(repo, books)
    return mcp.artifact_edit_diagram(
        artifact_id=books["diagram"], puml="auto-sync", dry_run=False, repo_root=str(repo),
    )


_WAYS: dict[str, Callable[[Path, dict[str, str], TestClient], dict[str, Any]]] = {
    "a restated member list": _by_a_restated_member_list,
    "a replaced composition": _by_a_replaced_composition,
    "a sync after the model lost it": _by_a_sync_after_the_model_lost_it,
}


@pytest.mark.parametrize("kind", list(_KINDS))
@pytest.mark.parametrize("way", list(_WAYS))
def test_what_the_diagram_states_of_an_entity_that_left_goes_with_it(
    repo: Path, books: dict[str, str], client: TestClient, way: str, kind: str,
) -> None:
    named = _KINDS[kind]
    before = named(stored(repo, books["diagram"]))
    of_the_archive = {books["Archive"], "archive-again", "icon:box"}
    assert of_the_archive & set(before), f"the fixture states {kind}"

    answer = _WAYS[way](repo, books, client)

    assert answer.get("wrote", True) is True, answer
    after = named(stored(repo, books["diagram"]))
    assert not of_the_archive & set(after)
    assert after == [one for one in before if one not in of_the_archive], "what is stated of the other stays"


@pytest.mark.parametrize("way", list(_WAYS))
def test_the_answer_names_what_went(repo: Path, books: dict[str, str], client: TestClient, way: str) -> None:
    answer = _WAYS[way](repo, books, client)

    said = " ".join(answer["warnings"])
    assert "archive-again" in said
    assert "'Cold'" in said
    assert not errors(answer)


def _stated_drawings_left_behind(repo: Path, books: dict[str, str]) -> None:
    """The Archive taken off the stored record by hand, as a merge leaves it: its drawings still stated."""
    (path,) = list((repo / "diagram-catalog" / "diagrams").glob("*books.puml"))
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(f"- {books['Archive']}\n", "", 1), encoding="utf-8")
    assert books["Archive"] not in stored(repo, books["diagram"])["entity-ids-used"]


def test_a_stored_diagram_stating_a_drawing_of_an_entity_it_does_not_hold_is_w390(
    repo: Path, books: dict[str, str],
) -> None:
    _stated_drawings_left_behind(repo, books)

    path = next((repo / "diagram-catalog" / "diagrams").glob("*books.puml"))
    verified = asyncio.run(mcp.artifact_verify(path=str(path), repo_root=str(repo), repo_scope="engagement"))

    (finding,) = [issue for issue in verified["issues"] if issue["code"] == "W390"]
    assert finding["severity"] == "warning"
    assert "a further drawing 'archive-again'" in finding["message"]
    assert books["Ledger"] not in finding["message"] and "ledger-again" not in finding["message"]


def test_a_diagram_whose_every_drawing_is_of_an_entity_it_holds_is_not_reported(
    repo: Path, books: dict[str, str],
) -> None:
    path = next((repo / "diagram-catalog" / "diagrams").glob("*books.puml"))
    verified = asyncio.run(mcp.artifact_verify(path=str(path), repo_root=str(repo), repo_scope="engagement"))

    assert "W390" not in {issue["code"] for issue in verified["issues"]}


def test_a_composition_replaced_without_a_member_and_stating_no_box_stores_no_box(
    repo: Path, books: dict[str, str], client: TestClient,
) -> None:
    """The canvas deletes a box it emptied and states the list of boxes left, which may be none: an empty
    list is a statement. Read as nothing stated where a member left in the same write, it kept every
    stored box, the deleted one and the member that left with it."""
    answered = client.put(f"/api/diagrams/{books['diagram']}", json={
        "diagram_type": "archimate-application", "name": "Books", "entity_ids": [books["Ledger"]],
        "connection_ids": [], "authored_groupings": [], "dry_run": False,
    })

    assert answered.status_code == 200, answered.text
    assert not stored(repo, books["diagram"]).get("authored-groupings")
