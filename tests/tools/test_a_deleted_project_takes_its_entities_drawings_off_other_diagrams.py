"""Deleting a model project takes its entities off the diagrams of other projects: by that way too,
everything such a diagram states of their drawings leaves with them, and the answer names what went.

The cascade had a rewrite of its own. It took the entities off the record and out of the boxes, and left
their further drawings, the bindings of those, their labels and their icons, so the diagram went on stating
drawings of entities the repository no longer held (W390 on the next verification). The places the layout
gave them were cut at the file's composition without a word, and the body was drawn again from the
diagram's own statements alone, which draws nothing of a diagram drawn from the model. The cascade now
reconciles each such diagram as every other deletion does (`refresh_diagram`), so the one owner says what
leaves (`diagram_recorded_entities.without_the_drawings_of`) and the answer says what the layout lost.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from src.domain.artifact_id import stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.write.group import artifact_group
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from tests.support.patched_diagrams import made, repository, stored, stored_text
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


def _git(repo: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=repo, check=True, capture_output=True)


def _component(repo: Path, name: str, group: str) -> str:
    return made(mcp.artifact_create_entity(
        artifact_type="application-component", name=name, group=group, dry_run=False, repo_root=str(repo),
    ))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = repository(tmp_path)
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    for slug in ("kept", "leaving"):
        assert artifact_group(
            kind="model-project", action="create", target=slug, name=slug.title(), dry_run=False,
            repo_root=str(root),
        )["wrote"]
    generate_static_includes(root)
    return root


@pytest.fixture
def books(repo: Path) -> dict[str, str]:
    """A diagram of the Ledger, which stays, and the Archive, whose project is deleted: each drawn twice,
    labelled, boxed and placed."""
    ids = {"Ledger": _component(repo, "Ledger", "kept"), "Archive": _component(repo, "Archive", "leaving")}
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Books", entity_ids=[ids["Ledger"], ids["Archive"]],
        diagram_entities={
            "occurrence": [{"id": "archive-again", "backing_entity_id": ids["Archive"]},
                           {"id": "ledger-again", "backing_entity_id": ids["Ledger"]}],
            "display_labels": {ids["Archive"]: "Cold store", "archive-again": "Cold copy",
                               ids["Ledger"]: "Hot store", "ledger-again": "Hot copy"},
        },
        authored_groupings=[{"label": "Cold", "entity-ids": [ids["Archive"], "archive-again"]},
                            {"label": "Hot", "entity-ids": [ids["Ledger"], "ledger-again"]}],
        keywords=["ledgers"], dry_run=False, repo_root=str(repo),
    ))
    placed = mcp.artifact_edit_diagram(
        artifact_id=ids["diagram"], dry_run=False, repo_root=str(repo),
        layout={"elements": {ids["Ledger"]: {"x": 40, "y": 60}, "ledger-again": {"x": 240, "y": 60},
                             ids["Archive"]: {"x": 40, "y": 260}, "archive-again": {"x": 240, "y": 260}}},
    )
    assert placed["wrote"], placed
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "fixture")
    return ids


def _project_deleted(repo: Path) -> dict[str, Any]:
    answer = artifact_group(
        kind="model-project", action="delete", target="leaving", confirm="leaving", dry_run=False,
        repo_root=str(repo),
    )
    shared_artifact_index([repo]).refresh()
    return answer


def test_the_fixture_states_every_kind_of_drawing_of_the_entity_that_leaves(repo: Path, books: dict[str, str]) -> None:
    held = stored(repo, books["diagram"])

    assert "archive-again" in [item["id"] for item in held["diagram-entities"]["occurrence"]]
    assert books["Archive"] in [binding["target"]["entity_id"] for binding in held["bindings"]]
    assert {"archive-again", "ledger-again"} <= set(held["layout"]["elements"])


def test_what_the_diagram_states_of_the_deleted_entities_goes_with_them(repo: Path, books: dict[str, str]) -> None:
    answer = _project_deleted(repo)

    assert answer.get("applied") is True, answer
    held = stored(repo, books["diagram"])
    statements = held["diagram-entities"]
    assert [item["id"] for item in statements["occurrence"]] == ["ledger-again"]
    assert [binding["target"]["entity_id"] for binding in held["bindings"]] == [books["Ledger"]]
    assert set(statements["display_labels"]) == {books["Ledger"], "ledger-again"}
    assert [box["entity-ids"] for box in held["authored-groupings"]] == [[books["Ledger"], "ledger-again"]]
    assert set(held["layout"]["elements"]) == {stable_id(books["Ledger"]), "ledger-again"}
    assert held["entity-ids-used"] == [books["Ledger"]]


def test_what_the_delete_does_not_touch_survives_it(repo: Path, books: dict[str, str]) -> None:
    """The cascade's own rewrite once passed the formatter eleven fields of twenty and dropped the rest,
    and later drew the body again from the diagram's statements alone, which emptied the picture of every
    diagram drawn from the model that stated a label, an icon or a further drawing."""
    before = stored(repo, books["diagram"])

    _project_deleted(repo)

    held, body = stored(repo, books["diagram"]), stored_text(repo, books["diagram"]).split("---\n", 2)[2]
    assert held["keywords"] == before["keywords"] == ["ledgers"]
    assert held["layout"]["elements"][stable_id(books["Ledger"])] == {"x": 40, "y": 60}
    assert "Hot store" in body and "Hot copy" in body, "the element that stays is still drawn, twice"
    assert "Cold" not in body


def test_the_answer_names_what_went_from_the_drawings_the_boxes_and_the_layout(
    repo: Path, books: dict[str, str],
) -> None:
    answer = _project_deleted(repo)

    said = " ".join(answer["warnings"])
    assert "further drawing archive-again" in said
    assert "'Cold'" in said
    assert "Dropped from the layout" in said and "archive-again" in said
    assert "ledger-again" not in said


def test_the_answer_names_no_place_on_the_machine_that_serves_it(repo: Path, books: dict[str, str]) -> None:
    """The cascade answers in an envelope of its own, which told what the reconcile said as it was said:
    "Rendered PNG: " and the picture's absolute path on the server."""
    import json

    answer = _project_deleted(repo)

    assert str(repo) not in json.dumps(answer) and str(repo.resolve()) not in json.dumps(answer), answer["warnings"]
    assert any("Rendered PNG: diagram-catalog/rendered/" in said for said in answer["warnings"])


def test_the_rewritten_diagram_states_no_drawing_of_an_entity_it_does_not_hold(
    repo: Path, books: dict[str, str],
) -> None:
    import asyncio

    _project_deleted(repo)

    path = next((repo / "diagram-catalog" / "diagrams").glob("*books.puml"))
    verified = asyncio.run(mcp.artifact_verify(path=str(path), repo_root=str(repo), repo_scope="engagement"))

    assert not [issue for issue in verified["issues"] if issue["code"] == "W390" or issue["severity"] == "error"]
