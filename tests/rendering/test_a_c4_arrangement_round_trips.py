"""A C4 view's stored positions are the positions read from its finished picture."""

from pathlib import Path

import pytest

from src.application.verification.artifact_verifier_syntax import find_plantuml_jar
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.mcp.artifact_mcp.write.diagram import artifact_create_diagram
from src.infrastructure.rendering.laid_out_rendering import finished_picture, stored_finishing
from src.infrastructure.rendering.layout.diagram_picture import plantuml_svg
from src.infrastructure.rendering.layout.plantuml_svg_reader import RelationText, read_rendered_picture
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

pytestmark = pytest.mark.skipif(find_plantuml_jar() is None, reason="PlantUML is not installed")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-C4" / "architecture-repository"
    for directory in ("model", "docs", "diagram-catalog/diagrams"):
        (root / directory).mkdir(parents=True)
    return root


def _picture(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg, relation_text=RelationText.LABEL_ONLY)
    assert isinstance(picture, RenderedPicture), picture
    return picture


@pytest.mark.parametrize(
    ("diagram_type", "scope_type", "item_type"),
    [
        ("c4-system-context", "software-system", "software-system"),
        ("c4-container", "software-system", "container"),
        ("c4-component", "container", "component"),
        ("c4-deployment", "software-system", "container"),
        ("c4-system-landscape", "software-system", "software-system"),
    ],
)
def test_a_stored_c4_layout_renders_at_its_stated_position(
    repo: Path, diagram_type: str, scope_type: str, item_type: str,
) -> None:
    scope = {"id": "scope", "label": "Scope", "scope": True}
    store = {"id": "store", "label": "Orders DB", "technology": "PostgreSQL"}
    entities: dict[str, object] = {scope_type: [scope, store]} if scope_type == item_type else {
        scope_type: [scope], item_type: [store],
    }
    created = artifact_create_diagram(
        name="Orders", diagram_type=diagram_type, diagram_entities=entities, repo_root=str(repo), dry_run=False,
    )
    assert created["wrote"], created
    path = repo / str(created["path"])
    before = parse_diagram_file(path)
    svg = plantuml_svg(before.puml_body, repo, diagram_type)
    original = _picture(svg)
    automatic, warnings = finished_picture(svg, stored_finishing(path, process_runtime_catalogs()))
    assert not warnings
    assert automatic == svg
    alias = next(alias for alias, element in original.elements.items() if "Orders DB" in element.label)
    original_extent = original.elements[alias].extent
    placed = {
        "x": round(original_extent.left) + 145, "y": round(original_extent.top) + 100,
        "w": round(original_extent.width) + 50, "h": round(original_extent.height) + 40,
    }

    answer = artifact_arrange_diagram(
        artifact_id=str(created["artifact_id"]),
        patch=LayoutPatch.model_validate({"elements": {"store": {"value": placed}}}),
        dry_run=False, repo_root=str(repo),
    )
    assert answer["wrote"], answer
    after = parse_diagram_file(path)
    assert before.puml_body == after.puml_body
    assert after.frontmatter["layout"]["elements"]["store"] == placed
    composed, warnings = finished_picture(svg, stored_finishing(path, process_runtime_catalogs()))
    assert not warnings
    picture = _picture(composed)
    assert picture.elements[alias].extent == Extent(
        placed["x"], placed["y"], placed["x"] + placed["w"], placed["y"] + placed["h"],
    )
    assert picture.elements[alias].label == original.elements[alias].label
    inside = original.elements[alias].inside
    assert picture.elements[alias].inside == inside
    if inside is not None:
        assert picture.boxes[inside].extent.encloses(picture.elements[alias].extent)
