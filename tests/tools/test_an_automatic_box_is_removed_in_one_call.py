"""An automatic box is removed in one call, over MCP and REST alike (B200 4.4, 4.6).

`delete_grouping` names the box as the layout read does: a grouping's id, or — for a box the renderer computes —
its rule key. Naming a rule key makes the boxes of that kind the diagram's own in the same write, then removes the
one named: the switch is stored off, the other boxes of the kind stay as they are drawn, and what the removed box
held stays on the diagram. The answer says what was written down, as an edit that turns the switch does.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_layout_wire import ArrangeIntent, LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test
from tests.tools.test_a_box_switch_is_turned_through_an_edit import diagram  # noqa: F401 - the fixture

INTENTS = TypeAdapter(list[ArrangeIntent])
BUSINESS = "rule:domain=business"

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


def _arrange(repo: Path, artifact_id: str, grouping: str, *, dry_run: bool) -> dict:
    return artifact_arrange_diagram(
        artifact_id=artifact_id, intents=INTENTS.validate_python([{"intent": "delete_grouping", "grouping": grouping}]),
        dry_run=dry_run, repo_root=str(repo),
    )


def _box_keys(repo: Path, artifact_id: str) -> dict[str, str]:
    read = read_whole_layout(artifact_id, repo_root=str(repo))
    return {str(box["key"]): str(box["kind"]) for box in read["boxes"]}  # type: ignore[attr-defined]


def test_the_layout_read_names_the_automatic_box_by_the_key_the_removal_takes(diagram: tuple[Path, str, Path]) -> None:  # noqa: F811
    repo, artifact_id, _path = diagram
    assert _box_keys(repo, artifact_id)[BUSINESS] == "domain"


def test_the_layout_read_names_an_own_box_as_its_author_does_without_the_stereotype_drawn_above_it(
    diagram: tuple[Path, str, Path],  # noqa: F811
) -> None:
    repo, artifact_id, _path = diagram
    assert mcp.artifact_edit_diagram(
        artifact_id=artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False, repo_root=str(repo),
    )["wrote"]

    read = read_whole_layout(artifact_id, repo_root=str(repo))

    assert {box["label"] for box in read["boxes"]} == {"Business", "Application"}  # type: ignore[attr-defined]


def test_removing_an_automatic_layer_box_makes_the_others_own_and_keeps_its_members(
    diagram: tuple[Path, str, Path],  # noqa: F811
) -> None:
    repo, artifact_id, path = diagram
    members = parse_frontmatter(path.read_text(encoding="utf-8"))["entity-ids-used"]

    answer = _arrange(repo, artifact_id, BUSINESS, dry_run=False)

    assert answer["wrote"], answer
    assert {box["label"] for box in answer["boxes_written_down"]} == {"Business", "Application"}  # type: ignore[attr-defined]
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    assert stored["rendering-options"] == {"layer_boxes": "own"}
    assert [entry["rule"] for entry in stored["authored-groupings"]] == [{"domain": "application"}]
    assert answer["authored_groupings"] == stored["authored-groupings"]
    assert stored["entity-ids-used"] == members, "what the box held stays on the diagram"
    assert BUSINESS not in _box_keys(repo, artifact_id), "and no box is computed for it again"


def test_a_dry_run_answers_the_same_and_writes_nothing(diagram: tuple[Path, str, Path]) -> None:  # noqa: F811
    repo, artifact_id, path = diagram
    before = path.read_text(encoding="utf-8")

    answer = _arrange(repo, artifact_id, BUSINESS, dry_run=True)

    assert answer["wrote"] is False and path.read_text(encoding="utf-8") == before
    assert len(answer["boxes_written_down"]) == 2  # type: ignore[arg-type]
    assert [entry["label"] for entry in answer["authored_groupings"]] == ["Application"]  # type: ignore[attr-defined]


def test_an_automatic_type_box_is_removed_the_same_way(diagram: tuple[Path, str, Path]) -> None:  # noqa: F811
    repo, artifact_id, path = diagram
    second = mcp.artifact_create_entity(
        artifact_type="business-actor", name="Auditor", summary="Auditor", dry_run=False, repo_root=str(repo),
    )
    members = [*parse_frontmatter(path.read_text(encoding="utf-8"))["entity-ids-used"], second["artifact_id"]]
    assert mcp.artifact_edit_diagram(
        artifact_id=artifact_id, entity_ids=members, rendering_options={"type_boxes": "automatic"}, dry_run=False,
        repo_root=str(repo),
    )["wrote"]
    (type_box,) = [key for key, kind in _box_keys(repo, artifact_id).items() if kind == "type"]

    answer = _arrange(repo, artifact_id, type_box, dry_run=False)

    assert answer["wrote"], answer
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    assert "rendering-options" not in stored, "type boxes are its own, the default, which is not stored"
    assert not stored.get("authored-groupings"), "the only type box went, and the layer boxes are still automatic"
    assert set(_box_keys(repo, artifact_id).values()) == {"domain"}
    assert len(stored["entity-ids-used"]) == 3


def test_a_rule_key_that_names_no_box_drawn_is_refused_with_those_that_are(diagram: tuple[Path, str, Path]) -> None:  # noqa: F811
    repo, artifact_id, path = diagram
    before = path.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="rule:domain=strategy.*rule:domain=business"):
        _arrange(repo, artifact_id, "rule:domain=strategy", dry_run=False)

    assert path.read_text(encoding="utf-8") == before


def test_a_rule_key_on_a_diagram_whose_boxes_of_that_kind_are_its_own_is_refused_with_the_way_on(
    diagram: tuple[Path, str, Path],  # noqa: F811
) -> None:
    repo, artifact_id, _path = diagram
    assert _arrange(repo, artifact_id, BUSINESS, dry_run=False)["wrote"]

    with pytest.raises(ValueError, match="its own.*by its id"):
        _arrange(repo, artifact_id, "rule:domain=application", dry_run=False)


@pytest.fixture
def client(diagram: tuple[Path, str, Path]) -> Iterator[TestClient]:  # noqa: F811
    repo = diagram[0]
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def test_the_arrange_route_removes_it_and_answers_as_mcp_does(
    diagram: tuple[Path, str, Path], client: TestClient,  # noqa: F811
) -> None:
    repo, artifact_id, path = diagram
    rehearsed = _arrange(repo, artifact_id, BUSINESS, dry_run=True)

    answer = client.post(
        f"/api/diagrams/{artifact_id}/layout/arrange",
        json={"intents": [{"intent": "delete_grouping", "grouping": BUSINESS}], "dry_run": False},
    )

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["wrote"] is True and not body["errors"], body
    assert body["boxes_written_down"] == rehearsed["boxes_written_down"]
    assert [entry["label"] for entry in body["authored_groupings"]] == ["Application"]
    assert parse_frontmatter(path.read_text(encoding="utf-8"))["rendering-options"] == {"layer_boxes": "own"}


def test_on_a_diagram_arranged_by_hand_the_removed_box_leaves_the_layout_too(diagram: tuple[Path, str, Path]) -> None:  # noqa: F811
    repo, artifact_id, path = diagram
    read = read_whole_layout(artifact_id, repo_root=str(repo))
    business = next(box for box in read["boxes"] if box["key"] == BUSINESS)  # type: ignore[attr-defined]
    at = business["extent"]
    sized = {"boxes": {BUSINESS: {"value": {
        "x": int(at["left"]), "y": int(at["top"]), "w": int(at["right"] - at["left"]) + 40,
        "h": int(at["bottom"] - at["top"]),
    }}}}
    arranged = artifact_arrange_diagram(
        artifact_id=artifact_id, patch=LayoutPatch.model_validate(sized), dry_run=False, repo_root=str(repo),
    )
    assert arranged["wrote"], arranged
    assert BUSINESS in parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["boxes"]

    answer = _arrange(repo, artifact_id, BUSINESS, dry_run=False)

    assert answer["wrote"] and not answer["errors"], answer
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    assert BUSINESS not in (stored["layout"].get("boxes") or {})
    assert len(stored["layout"]["elements"]) == 2, "both elements keep their places"
