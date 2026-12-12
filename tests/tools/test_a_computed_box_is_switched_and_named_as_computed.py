"""Which boxes an ArchiMate diagram computes is decided by its box switches, and a finding against a
computed box says that it is one.

`authored_groupings` with one `rule: {domain}` per layer was described as the diagram's whole list of
boxes — "no domain or type box is computed" — while the type boxes inside each layer were still drawn, and
a layer without a ruled box still got a computed one: since the switches (`layer_boxes`, `type_boxes`), a
rule replaces the computed box of its own rule and nothing else. The description now says what the product
does. A finding of the rendered picture against such a box named it like a box the author placed, so it
read as a fault in a statement nobody made.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.domain.artifact_id import stable_id
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.edit_tool_descriptions import GROUPING_RULES_AND_IDS
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from tests.support.patched_diagrams import entity, made, repository, stored_text
from tests.support.rendered_pictures import plantuml_available

pytestmark = [
    pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found"),
    pytest.mark.usefixtures("plantuml_syntax_check"),  # the picture's rules are what is asked about
]

_ELEMENTS = (("requirement", "Keep"), ("requirement", "Audit"), ("goal", "Trust"), ("goal", "Speed"),
             ("application-component", "Ledger"), ("business-actor", "Clerk"))
_RULED = [{"label": "Motivation", "rule": {"domain": "motivation"}},
          {"label": "Application", "rule": {"domain": "application"}}]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = repository(tmp_path)
    generate_static_includes(root)
    return root


@pytest.fixture
def ids(repo: Path) -> dict[str, str]:
    held = {name: entity(repo, kind, name) for kind, name in _ELEMENTS}
    for source, target in (("Keep", "Trust"), ("Audit", "Speed"), ("Keep", "Speed"), ("Audit", "Trust")):
        assert mcp.artifact_add_connection(
            source_entity=held[source], connection_type="archimate-influence", target_entity=held[target],
            dry_run=False, repo_root=str(repo),
        )["wrote"]
    return held


def _boxes_drawn(repo: Path, ids: dict[str, str], **stated: Any) -> list[str]:
    """The alias of each box the stored body draws, in order."""
    diagram = made(mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Layers", entity_ids=list(ids.values()),
        authored_groupings=_RULED, dry_run=False, repo_root=str(repo), **stated,
    ))
    return [
        line.split(" as ")[1].split(" ")[0] for line in stored_text(repo, diagram).splitlines()
        if line.lstrip().startswith("rectangle") and "Grouping>>" in line
    ]


def test_a_ruled_layer_box_leaves_the_other_computed_boxes_to_their_switches(repo: Path, ids: dict[str, str]) -> None:
    drawn = _boxes_drawn(repo, ids, rendering_options={"type_boxes": "automatic"})

    assert [alias for alias in drawn if alias.startswith("GRPA_")] == ["GRPA_1", "GRPA_2"], "the two stated"
    assert [alias for alias in drawn if alias.startswith("GRPT_")], "type boxes are still computed inside them"
    assert "DOM_business" in drawn, "and the layer no grouping rules still gets its computed box"


def test_with_both_switches_own_the_stated_groupings_are_the_whole_list_of_boxes(
    repo: Path, ids: dict[str, str],
) -> None:
    drawn = _boxes_drawn(repo, ids, rendering_options={"layer_boxes": "own", "type_boxes": "own"})

    assert drawn == ["GRPA_1", "GRPA_2"]


def test_the_description_of_a_ruled_grouping_says_what_decides_the_computed_boxes() -> None:
    assert "layer_boxes" in GROUPING_RULES_AND_IDS and "type_boxes" in GROUPING_RULES_AND_IDS
    assert "no domain or type box is computed" not in GROUPING_RULES_AND_IDS


def _placed_too_close(repo: Path, ids: dict[str, str]) -> dict[str, dict[str, Any]]:
    """The requirements and the goals placed so that the type boxes fitted round them overlap."""
    diagram = made(mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Close", entity_ids=list(ids.values()), authored_groupings=_RULED,
        rendering_options={"type_boxes": "automatic"}, dry_run=False, repo_root=str(repo),
    ))
    at = {name: stable_id(artifact_id) for name, artifact_id in ids.items()}
    answer = mcp.artifact_edit_diagram(artifact_id=diagram, dry_run=False, repo_root=str(repo), layout={
        "elements": {at["Keep"]: {"x": 60, "y": 80}, at["Audit"]: {"x": 60, "y": 150},
                     at["Trust"]: {"x": 172, "y": 80}, at["Speed"]: {"x": 172, "y": 150},
                     at["Ledger"]: {"x": 60, "y": 380}, at["Clerk"]: {"x": 400, "y": 380}},
        "boxes": {"rule:domain=motivation": {"x": 20, "y": 20, "w": 340, "h": 220}},
    })
    assert answer["wrote"], answer
    return {issue["code"]: issue for issue in answer["verification"]["issues"]}


def test_a_finding_against_computed_boxes_says_they_are_computed_and_what_moves_them(
    repo: Path, ids: dict[str, str],
) -> None:
    over_each_other = _placed_too_close(repo, ids)["W372"]

    assert "«Requirements» and «Goals»" in over_each_other["message"], "the fixture's finding"
    assert "«Requirements», «Goals» are boxes drawn automatically" in over_each_other["message"]
    assert "Move the elements inside" in over_each_other["message"]


def test_a_finding_that_names_no_computed_box_says_nothing_of_one(repo: Path, ids: dict[str, str]) -> None:
    along_a_line = _placed_too_close(repo, ids)["W382"]

    assert "drawn automatically" not in along_a_line["message"]
