"""A diagram is arranged on the canvas only where its type says it is (`arranges_on_canvas`).

The GUI decided "the canvas arranges this" by the `archimate` prefix of a type's name, and the layout writes
decided nothing. The diagram-type catalogue now states it, `/api/diagram-types` serves it, and the layout
patch and the arrangement — over REST and MCP alike — refuse a diagram of a type that says no, naming the
types that arrange.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_wire import CreateGrouping, LayoutPatch
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.rest.routers.diagrams.types import list_diagram_types
from tests.support.rendered_pictures import RenderedModel, plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


def test_the_type_list_says_which_types_are_arranged_on_the_canvas() -> None:
    listed = {row["key"]: row for row in list_diagram_types(process_runtime_catalogs())}
    assert listed["archimate-layered"]["arranges_on_canvas"] is True
    assert listed["c4-container"]["arranges_on_canvas"] is True


def test_the_type_list_says_which_types_edit_their_own_content_on_the_canvas() -> None:
    listed = {row["key"]: row for row in list_diagram_types(process_runtime_catalogs())}
    assert listed["sequence"]["edits_content_on_canvas"] is True
    assert listed["activity"]["edits_content_on_canvas"] is True
    assert listed["archimate-layered"]["edits_content_on_canvas"] is False
    assert listed["c4-container"]["edits_content_on_canvas"] is False


def test_a_data_type_diagram_is_both_laid_out_and_edited_on_the_canvas() -> None:
    """DT-28: its content and its layout are edited in one session, so the two answers are independent."""
    listed = {row["key"]: row for row in list_diagram_types(process_runtime_catalogs())}
    assert listed["datatype"]["arranges_on_canvas"] is True
    assert listed["datatype"]["edits_content_on_canvas"] is True
    assert listed["sequence"]["arranges_on_canvas"] is False
    assert listed["activity"]["arranges_on_canvas"] is False


def _retype(model: RenderedModel, diagram_type: str) -> Path:
    path = Path(model.scenes["top-to-bottom"].path)
    text = path.read_text(encoding="utf-8")
    assert "diagram-type: archimate-layered" in text
    path.write_text(text.replace("diagram-type: archimate-layered", f"diagram-type: {diagram_type}"), encoding="utf-8")
    return path


def test_a_layout_write_refuses_a_type_that_is_not_arranged_and_names_those_that_are(
    rendered_model: RenderedModel,
) -> None:
    path = _retype(rendered_model, "sequence")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="not arranged on the canvas") as refused:
        artifact_arrange_diagram(
            artifact_id=path.stem, patch=LayoutPatch(), dry_run=False, repo_root=str(rendered_model.repo),
        )
    assert all(kind in str(refused.value) for kind in ("sequence", "archimate-layered", "c4-container"))
    assert path.read_bytes() == before


def test_grouping_changes_are_refused_before_measuring_a_projected_diagram(rendered_model: RenderedModel) -> None:
    path = _retype(rendered_model, "c4-container")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="projection determines its elements, relations and boundaries"):
        artifact_arrange_diagram(
            artifact_id=path.stem,
            intents=[CreateGrouping(intent="create_grouping", label="New boundary", keys=["one"])],
            dry_run=False, repo_root=str(rendered_model.repo),
        )
    assert path.read_bytes() == before
