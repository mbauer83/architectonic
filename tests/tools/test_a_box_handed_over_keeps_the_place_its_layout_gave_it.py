"""A computed box handed over to the diagram is drawn where the diagram's layout placed it.

A stored layout places a computed box under its rule key; turning that box's switch off writes the box down as a
grouping with an id. The write placed nothing under the id, so the grouping was fitted round its members: a box
the author had widened or moved sprang back to its least extent, and the picture changed under a switch whose
rule is that nothing moves. The rule's entry stays, so a box given back is drawn where it was as well.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.diagram_composition import DiagramReplacement
from src.infrastructure.diagram_layout_wire import ArrangeIntent, LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram, artifact_replace_diagram
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available
from tests.tools.test_a_box_switch_is_turned_through_an_edit import diagram  # noqa: F401 - the fixture

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

BUSINESS, APPLICATION = "rule:domain=business", "rule:domain=application"
WIDER = 40


def _box(repo: Path, artifact_id: str, label: str) -> dict[str, object]:
    read = read_whole_layout(artifact_id, repo_root=str(repo))
    return next(box for box in read["boxes"] if box["label"] == label)  # type: ignore[attr-defined]


def _widened(repo: Path, artifact_id: str) -> dict[str, int]:
    """The Business box placed by the layout wider than it is fitted, so a refit would show; where it is drawn."""
    drawn = _drawn_at(repo, artifact_id, "Business")
    placed = {**drawn, "w": drawn["w"] + WIDER}
    arranged = artifact_arrange_diagram(
        artifact_id=artifact_id, patch=LayoutPatch.model_validate({"boxes": {BUSINESS: {"value": placed}}}),
        dry_run=False, repo_root=str(repo),
    )
    assert arranged["wrote"], arranged
    return placed


def _drawn_at(repo: Path, artifact_id: str, label: str) -> dict[str, int]:
    at = _box(repo, artifact_id, label)["extent"]
    assert isinstance(at, dict)
    return {
        "x": round(at["left"]), "y": round(at["top"]),
        "w": round(at["right"] - at["left"]), "h": round(at["bottom"] - at["top"]),
    }


def _grouping_id(path: Path, label: str) -> str:
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    return next(str(entry["id"]) for entry in stored["authored-groupings"] if entry["label"] == label)


def test_turning_the_switch_off_draws_the_grouping_where_the_layout_placed_the_box(
    diagram: tuple[Path, str, Path],  # noqa: F811
) -> None:
    repo, artifact_id, path = diagram
    placed = _widened(repo, artifact_id)
    assert _drawn_at(repo, artifact_id, "Business") == placed

    answer = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"], answer
    business = _grouping_id(path, "Business")
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["boxes"]
    assert stored[business] == placed, "the grouping is placed where its rule placed the box"
    assert stored[BUSINESS] == placed, "and the rule keeps its place, for the box given back"
    assert _drawn_at(repo, artifact_id, "Business") == placed

    given_back = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, rendering_options={"layer_boxes": "automatic"}, dry_run=False,
        repo_root=str(repo),
    )

    assert given_back["wrote"], given_back
    assert _drawn_at(repo, artifact_id, "Business") == placed


def test_removing_one_automatic_box_draws_the_others_where_the_layout_placed_them(
    diagram: tuple[Path, str, Path],  # noqa: F811
) -> None:
    repo, artifact_id, path = diagram
    placed = _widened(repo, artifact_id)

    answer = artifact_arrange_diagram(
        artifact_id=artifact_id,
        intents=TypeAdapter(list[ArrangeIntent]).validate_python(
            [{"intent": "delete_grouping", "grouping": APPLICATION}]),
        dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] and not answer["errors"], answer
    business = _grouping_id(path, "Business")
    assert parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["boxes"][business] == placed
    assert _drawn_at(repo, artifact_id, "Business") == placed


@pytest.mark.parametrize("with_a_patch", [False, True], ids=["layout-kept", "layout-patched"])
def test_a_replacement_turning_the_switch_draws_the_grouping_where_the_layout_placed_the_box(
    diagram: tuple[Path, str, Path], with_a_patch: bool,  # noqa: F811
) -> None:
    repo, artifact_id, path = diagram
    placed = _widened(repo, artifact_id)
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    replacement = DiagramReplacement.model_validate({
        "diagram_type": stored["diagram-type"], "name": stored["name"],
        "entity_ids": stored["entity-ids-used"], "connection_ids": stored["connection-ids-used"],
        "rendering_options": {"layer_boxes": "own"}, "dry_run": False,
        **({"layout_patch": {"z": {BUSINESS: {"value": 1}}}} if with_a_patch else {}),
    })

    answer = artifact_replace_diagram(artifact_id=artifact_id, replacement=replacement, repo_root=str(repo))

    assert answer["wrote"], answer
    business = _grouping_id(path, "Business")
    assert parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["boxes"][business] == placed
    assert _drawn_at(repo, artifact_id, "Business") == placed
