"""The in-process MCP arrangement surface moves and routes projected C4 content."""

from pathlib import Path

import pytest

from src.application.repo_path_helpers import rendered_path_for
from src.application.verification.artifact_verifier_syntax import find_plantuml_jar
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.layout.route_quality import square_course
from src.infrastructure.diagram_layout_wire import CreateGrouping, DeleteGrouping, LayoutPatch
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.mcp.artifact_mcp.write.diagram import artifact_create_diagram
from src.infrastructure.rendering.layout.plantuml_svg_reader import RelationText, read_rendered_picture
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.diagram_layout_pages import read_whole_layout

pytestmark = pytest.mark.skipif(find_plantuml_jar() is None, reason="PlantUML is not installed")


@pytest.fixture
def container_diagram(tmp_path: Path) -> tuple[Path, Path, str]:
    repo = tmp_path / "engagements" / "ENG-C4" / "architecture-repository"
    for directory in ("model", "docs", "diagram-catalog/diagrams"):
        (repo / directory).mkdir(parents=True)
    created = artifact_create_diagram(
        name="Orders",
        diagram_type="c4-container",
        diagram_entities={
            "software-system": [{"id": "system", "label": "Orders"}],
            "person": [{"id": "client", "label": "Customer", "alias": "customer"}],
            "container": [{"id": "store", "label": "Order database", "alias": "orders", "technology": "SQLite"}],
        },
        diagram_connections=[{"id": "lookup", "conn_type": "c4-uses", "source": "client", "target": "store",
                              "label": "Looks up order"}],
        repo_root=str(repo), dry_run=False,
    )
    assert created["wrote"], created
    return repo, repo / str(created["path"]), str(created["artifact_id"])


def test_move_resize_and_bend_are_written_and_drawn(container_diagram: tuple[Path, Path, str]) -> None:
    repo, path, artifact_id = container_diagram
    before = parse_diagram_file(path)
    read = read_whole_layout(artifact_id, repo_root=str(repo))
    assert {"key": "lookup", "source": "client", "target": "store"} in read["relations"]
    patch = LayoutPatch.model_validate({
        "elements": {
            "client": {"value": {"x": 60, "y": 100, "w": 160, "h": 160}},
            "store": {"value": {"x": 500, "y": 160, "w": 170, "h": 130}},
            "system": {"value": {"x": 460, "y": 60, "w": 250, "h": 260}},
        },
        "relations": {"lookup": {"value": {
            "from": {"side": "right", "at": 0.5}, "to": {"side": "left", "at": 0.5},
            "via": [[330, 180], [330, 225]],
        }}},
    })
    arranged = artifact_arrange_diagram(artifact_id=artifact_id, patch=patch, repo_root=str(repo), dry_run=False)
    assert arranged["wrote"], arranged
    stored = parse_diagram_file(path)
    assert stored.puml_body == before.puml_body
    assert stored.frontmatter["layout"]["relations"]["lookup"]["via"] == [[330, 180], [330, 225]]

    svg = rendered_path_for(path, repo, suffix=".svg").read_text(encoding="utf-8")
    picture = read_rendered_picture(svg, relation_text=RelationText.LABEL_ONLY)
    assert isinstance(picture, RenderedPicture), picture
    assert picture.elements["customer"].extent == Extent(60, 100, 220, 260)
    assert picture.elements["orders"].extent == Extent(500, 160, 670, 290)
    boundary = picture.boxes[picture.elements["orders"].inside]
    assert boundary.extent == Extent(460, 60, 710, 320)
    relation, = picture.relations
    assert relation.label == "Looks up order"
    assert relation.second_marks and relation.second_marks[0].filled
    assert any(point.x == 330 for point in square_course(relation.path))

    moved = LayoutPatch.model_validate({"elements": {"client": {"value": {"x": 70, "y": 100, "w": 160, "h": 160}}}})
    answer = artifact_arrange_diagram(artifact_id=artifact_id, patch=moved, repo_root=str(repo), dry_run=False)
    assert answer["wrote"], answer
    rerendered = read_rendered_picture(
        rendered_path_for(path, repo, suffix=".svg").read_text(encoding="utf-8"), relation_text=RelationText.LABEL_ONLY,
    )
    assert isinstance(rerendered, RenderedPicture), rerendered
    assert rerendered.elements["customer"].extent == Extent(70, 100, 230, 260)
    assert parse_diagram_file(path).puml_body == before.puml_body


@pytest.mark.parametrize("intent", [
    CreateGrouping(intent="create_grouping", label="New boundary", keys=["store"]),
    DeleteGrouping(intent="delete_grouping", grouping="system"),
])
def test_arrange_refuses_content_changes(
    container_diagram: tuple[Path, Path, str], intent: CreateGrouping | DeleteGrouping,
) -> None:
    repo, path, artifact_id = container_diagram
    before = path.read_bytes()
    with pytest.raises(ValueError, match="projection determines its elements, relations and boundaries"):
        artifact_arrange_diagram(artifact_id=artifact_id, intents=[intent], repo_root=str(repo), dry_run=False)
    assert path.read_bytes() == before


def test_a_patch_cannot_introduce_a_shape(container_diagram: tuple[Path, Path, str]) -> None:
    repo, path, artifact_id = container_diagram
    before = path.read_bytes()
    with pytest.raises(ValueError, match="projected.*invented"):
        artifact_arrange_diagram(
            artifact_id=artifact_id,
            patch=LayoutPatch.model_validate({"elements": {"invented": {"value": {"x": 1, "y": 1}}}}),
            repo_root=str(repo), dry_run=False,
        )
    assert path.read_bytes() == before


def test_a_patch_cannot_add_a_box_that_only_another_type_computes(container_diagram: tuple[Path, Path, str]) -> None:
    repo, path, artifact_id = container_diagram
    before = path.read_bytes()
    patch = LayoutPatch.model_validate({"boxes": {"rule:domain=application": {"value": {"x": 1, "y": 1}}}})
    with pytest.raises(ValueError, match="projected.*rule:domain=application"):
        artifact_arrange_diagram(artifact_id=artifact_id, patch=patch, repo_root=str(repo), dry_run=False)
    assert path.read_bytes() == before
