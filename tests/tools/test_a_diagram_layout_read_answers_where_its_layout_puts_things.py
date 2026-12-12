"""`artifact_query_diagram_layout` answers each element and box where the diagram's stated layout draws it.

An agent states a route in the picture's coordinates: its bends are points, and where they go depends on
where the elements are. The read answered every extent where PlantUML put the shape before the stated layout
moved it, so an element placed at (520, 320) read as sitting at (7, 216), and a bend computed from it missed
the element by hundreds of units. The rendered picture is the reference: what the read answers is where the
picture draws it (`compose`), a whole grown round its parts included.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


def _wrote(answer: dict[str, Any]) -> dict[str, Any]:
    assert answer["wrote"], answer
    return answer


@pytest.fixture
def placed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, dict[str, str], str]]:
    """A whole composing a part and serving a third element, the whole stated smaller than its part needs."""
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for repository in (root, enterprise):
        for directory in ("model", "docs", "diagram-catalog/diagrams"):
            (repository / directory).mkdir(parents=True)
    generate_static_includes(root)
    where = str(root)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", where)
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    ids = {
        name: str(_wrote(mcp.artifact_create_entity(
            artifact_type="application-component", name=name, summary="placed", dry_run=False, repo_root=where,
        ))["artifact_id"]).rsplit(".", 1)[0]
        for name in ("Intake", "Store", "Parser")
    }
    for target, kind in (("Store", "archimate-serving"), ("Parser", "archimate-composition")):
        _wrote(mcp.artifact_add_connection(
            source_entity=ids["Intake"], connection_type=kind, target_entity=ids[target], dry_run=False,
            repo_root=where,
        ))
    diagram = str(_wrote(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Placed", entity_ids=list(ids.values()), dry_run=False,
        repo_root=where,
    ))["artifact_id"])
    placing = LayoutPatch.model_validate({"elements": {
        ids["Intake"]: {"value": {"x": 40, "y": 40, "w": 100, "h": 60}},
        ids["Store"]: {"value": {"x": 520, "y": 320}},
    }})
    _wrote(artifact_arrange_diagram(artifact_id=diagram, dry_run=False, repo_root=where, patch=placing))
    yield diagram, ids, where


def _extent_of(read: dict[str, Any], key: str) -> dict[str, float]:
    (row,) = [row for listed in ("elements", "boxes") for row in read[listed] if row["key"] == key]
    return row["extent"]


def test_an_element_reads_where_its_layout_entry_puts_it(placed: tuple[str, dict[str, str], str]) -> None:
    diagram, ids, where = placed

    store = _extent_of(read_whole_layout(diagram, where), ids["Store"])

    assert (store["left"], store["top"]) == (520, 320)


def test_a_whole_reads_from_its_stated_corner_grown_round_its_part(
    placed: tuple[str, dict[str, str], str],
) -> None:
    diagram, ids, where = placed
    read = read_whole_layout(diagram, where)

    whole, part = _extent_of(read, ids["Intake"]), _extent_of(read, ids["Parser"])

    # A box is fitted round what it holds and takes in what its entry states; its title may widen it about
    # its middle, so its left edge may lie left of the stated corner, never right of it.
    assert whole["top"] == 40 and whole["left"] <= 40
    assert whole["right"] - whole["left"] > 100 and whole["bottom"] - whole["top"] > 60
    assert whole["left"] <= part["left"] and part["right"] <= whole["right"]
    assert whole["top"] <= part["top"] and part["bottom"] <= whole["bottom"]


def test_the_canvas_holds_everything_the_layout_places(placed: tuple[str, dict[str, str], str]) -> None:
    diagram, ids, where = placed
    read = read_whole_layout(diagram, where)

    store, canvas = _extent_of(read, ids["Store"]), read["canvas"]

    assert canvas["right"] >= store["right"] and canvas["bottom"] >= store["bottom"]
