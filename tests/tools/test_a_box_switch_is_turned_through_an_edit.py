"""A diagram's box switches are turned through the edit every surface makes (B200 4.3, 6).

Unchecking a switch over MCP writes the boxes drawn now down as the diagram's own and answers what it wrote
down; re-checking gives them back and answers what it replaced. A dry run answers the same without writing.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture()
def diagram(tmp_path: Path) -> tuple[Path, str, Path]:
    """A layered view over a business process served by an application service: two layers, two layer boxes."""
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)

    def entity(artifact_type: str, name: str) -> str:
        made = mcp.artifact_create_entity(
            artifact_type=artifact_type, name=name, summary=name, dry_run=False, repo_root=str(repo),
        )
        assert made["wrote"], made
        return str(made["artifact_id"])

    process, service = entity("business-actor", "Clerk"), entity("application-component", "Order API")
    connected = mcp.artifact_add_connection(
        source_entity=service, connection_type="archimate-association", target_entity=process, dry_run=False,
        repo_root=str(repo),
    )
    assert connected["wrote"], connected
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Ordering", entity_ids=[process, service], dry_run=False,
        repo_root=str(repo),
    )
    assert created["wrote"], created
    return repo, str(created["artifact_id"]), repo / str(created["path"])


def _edit(repo: Path, artifact_id: str, **changes: object) -> dict:
    return mcp.artifact_edit_diagram(artifact_id=artifact_id, repo_root=str(repo), **changes)  # type: ignore[arg-type]


def test_unchecking_layer_boxes_writes_them_down_and_answers_what_it_wrote(diagram: tuple[Path, str, Path]) -> None:
    repo, artifact_id, path = diagram

    answer = _edit(repo, artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False)

    assert answer["wrote"], answer
    assert {(box["kind"], box["rule"]) for box in answer["boxes_written_down"]} == {
        ("domain", "domain=business"), ("domain", "domain=application"),
    }
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    assert stored["rendering-options"] == {"layer_boxes": "own"}
    assert [entry["rule"] for entry in stored["authored-groupings"]] == [
        {"domain": "business"}, {"domain": "application"},
    ]
    assert all(entry.get("id") for entry in stored["authored-groupings"]), "the write gives each its id"


def test_rechecking_gives_the_boxes_back_and_a_dry_run_says_so_first(diagram: tuple[Path, str, Path]) -> None:
    repo, artifact_id, path = diagram
    assert _edit(repo, artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False)["wrote"]
    before = path.read_text(encoding="utf-8")

    rehearsed = _edit(repo, artifact_id, rendering_options={"layer_boxes": "automatic"}, dry_run=True)

    assert {box["label"] for box in rehearsed["boxes_replaced"]} == {"Business", "Application"}
    assert path.read_text(encoding="utf-8") == before, "a dry run writes nothing"

    answer = _edit(repo, artifact_id, rendering_options={"layer_boxes": "automatic"}, dry_run=False)

    assert answer["wrote"] and len(answer["boxes_replaced"]) == 2
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    assert not stored.get("authored-groupings") and not stored.get("rendering-options")


def test_an_edit_that_turns_no_switch_answers_no_boxes(diagram: tuple[Path, str, Path]) -> None:
    repo, artifact_id, _path = diagram

    answer = _edit(repo, artifact_id, rendering_options={"direction": "left_to_right"}, dry_run=False)

    assert answer["boxes_written_down"] == [] and answer["boxes_replaced"] == []


def test_an_own_box_an_edit_empties_is_left_out_of_the_saved_diagram_and_the_answer_says_so(
    diagram: tuple[Path, str, Path],
) -> None:
    """Owner, B200: a saved diagram never holds an empty box. The layer the box held left, so the box goes."""
    repo, artifact_id, path = diagram
    assert _edit(repo, artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False)["wrote"]
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    application_only = [one for one in stored["entity-ids-used"] if one.startswith("APP@")]

    answer = _edit(repo, artifact_id, entity_ids=application_only, dry_run=False)

    assert answer["wrote"], answer
    assert [entry["label"] for entry in parse_frontmatter(path.read_text(encoding="utf-8"))["authored-groupings"]] == [
        "Application",
    ]
    assert any("“Business”" in warning and "empty" in warning for warning in answer["warnings"]), answer["warnings"]


def test_an_empty_box_stated_over_mcp_is_left_out_and_named(diagram: tuple[Path, str, Path]) -> None:
    repo, artifact_id, path = diagram
    stated = [
        {"label": "Names nobody", "entity-ids": ["APP@1700000000.nobody.n"]},
        {"label": "Strategy", "rule": {"domain": "strategy"}},
        {"label": "Application", "rule": {"domain": "application"}},
    ]

    answer = _edit(repo, artifact_id, authored_groupings=stated, dry_run=False)

    assert answer["wrote"], answer
    labels = [entry["label"] for entry in parse_frontmatter(path.read_text(encoding="utf-8"))["authored-groupings"]]
    assert labels == ["Application"]
    (said,) = [warning for warning in answer["warnings"] if "empty" in warning]
    assert "“Names nobody”" in said and "“Strategy”" in said


def test_an_empty_box_a_file_holds_from_before_is_named_by_the_verifier(diagram: tuple[Path, str, Path]) -> None:
    """W388 remains for content that predates the rule, or a hand edit."""
    repo, _artifact_id, path = diagram
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(
        "diagram-type: archimate-layered\n",
        "diagram-type: archimate-layered\nauthored-groupings:\n- id: g-strat1\n  label: Strategy\n"
        "  rule:\n    domain: strategy\n", 1,
    ), encoding="utf-8")

    verified = asyncio.run(mcp.artifact_verify(path=str(path), repo_root=str(repo), repo_scope="engagement"))

    (issue,) = [issue for issue in verified["issues"] if issue["code"] == "W388"]
    assert "“Strategy”" in issue["message"]


def test_the_rest_preview_answers_what_the_mcp_edit_writes(diagram: tuple[Path, str, Path]) -> None:
    """Parity: the form's preview over REST writes the same boxes down that the MCP edit does, without writing."""
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from src.application.artifacts.repository import ArtifactRepository  # noqa: PLC0415
    from src.application.artifacts.visibility import UNRESTRICTED  # noqa: PLC0415
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
    from src.infrastructure.rest.routers import state as s  # noqa: PLC0415
    from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router  # noqa: PLC0415
    from tests.support.api_app import build_api_app  # noqa: PLC0415
    from tests.support.rest_state import reset_state_for_test  # noqa: PLC0415

    repo, artifact_id, path = diagram
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            answer = client.post("/api/diagrams/preview", json={
                "diagram_type": "archimate-layered", "name": "Ordering", "entity_ids": stored["entity-ids-used"],
                "connection_ids": stored.get("connection-ids-used") or [],
                "rendering_options": {"layer_boxes": "own"},
            })
    finally:
        reset_state_for_test()
    assert answer.status_code == 200, answer.text
    previewed = answer.json()

    written = _edit(repo, artifact_id, rendering_options={"layer_boxes": "own"}, dry_run=False)

    named = previewed["boxes_written_down"]
    stated = [{key: value for key, value in one.items() if value is not None} for one in named]
    assert stated == written["boxes_written_down"]
    assert [entry["rule"] for entry in previewed["authored_groupings"]] == [
        entry["rule"] for entry in parse_frontmatter(path.read_text(encoding="utf-8"))["authored-groupings"]
    ]


def test_the_canvas_preview_turns_a_switch_and_answers_the_groupings_its_save_writes(
    diagram: tuple[Path, str, Path],
) -> None:
    """The canvas stages an uncheck: its preview writes the boxes down and answers them, so the session edits the
    boxes its save stores; the save then adds nothing to them (the write-down is its own fixed point)."""
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from src.application.artifacts.repository import ArtifactRepository  # noqa: PLC0415
    from src.application.artifacts.visibility import UNRESTRICTED  # noqa: PLC0415
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
    from src.infrastructure.rest.routers import state as s  # noqa: PLC0415
    from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router  # noqa: PLC0415
    from tests.support.api_app import build_api_app  # noqa: PLC0415
    from tests.support.rest_state import reset_state_for_test  # noqa: PLC0415

    repo, artifact_id, path = diagram
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            answer = client.post(f"/api/diagrams/{artifact_id}/layout/geometry/preview", json={
                "diagram_type": "archimate-layered", "name": "Ordering", "entity_ids": stored["entity-ids-used"],
                "connection_ids": stored.get("connection-ids-used") or [],
                "rendering_options": {"type_boxes": "own", "layer_boxes": "own"},
            })
    finally:
        reset_state_for_test()
    assert answer.status_code == 200, answer.text
    previewed = answer.json()

    assert {one["label"] for one in previewed["boxes_written_down"]} == {"Business", "Application"}
    saved = _edit(
        repo, artifact_id, authored_groupings=previewed["authored_groupings"],
        rendering_options={"type_boxes": "own", "layer_boxes": "own"}, dry_run=False,
    )
    assert saved["wrote"] and saved["boxes_written_down"] == [], saved
