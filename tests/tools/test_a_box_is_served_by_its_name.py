"""Every box the canvas is given is named as its author named it, without the stereotype PlantUML draws with it.

A stated grouping's box was served as `«BusinessGrouping» Business` until its title was read without the
stereotype run. An element drawn holding its parts is a box too, and was still served with its type set
under its name (`Order Service «Application Component»`): the canvas offered "drop into" and named the
focused box by that.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture()
def composed(tmp_path: Path) -> tuple[Path, str]:
    """A component composed of another, drawn nested: the whole is a box of the element kind."""
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)

    def entity(name: str) -> str:
        made = mcp.artifact_create_entity(
            artifact_type="application-component", name=name, summary=name, dry_run=False, repo_root=str(repo),
        )
        assert made["wrote"], made
        return str(made["artifact_id"])

    whole, part = entity("Order Service"), entity("Order Validator")
    connected = mcp.artifact_add_connection(
        source_entity=whole, connection_type="archimate-composition", target_entity=part, dry_run=False,
        repo_root=str(repo),
    )
    assert connected["wrote"], connected
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Ordering", entity_ids=[whole, part], dry_run=False,
        repo_root=str(repo),
    )
    assert created["wrote"], created
    return repo, str(created["artifact_id"])


def test_an_element_holding_its_parts_is_served_by_its_name(composed: tuple[Path, str]) -> None:
    repo, artifact_id = composed

    boxes = read_whole_layout(artifact_id, repo_root=str(repo))["boxes"]

    element_boxes = [box for box in boxes if box["kind"] == "element"]
    assert element_boxes, f"the fixture draws the whole as a box: {boxes}"
    assert [box["label"] for box in element_boxes] == ["Order Service"]
