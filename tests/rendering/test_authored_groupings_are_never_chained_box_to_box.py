"""The boxes a diagram states are never tied to each other by a hidden edge.

The authored-grouping generator chained each box to the next one by their own aliases
(`GRPA_4 -[hidden]down- GRPA_5`) wherever no arrow joined them, to keep the declared order top to
bottom. A hidden edge between two clusters is one of the shapes GraphViz throws
`IllegalStateException` on, and PlantUML draws the stack trace as the picture: "Why Assurance —
Motivation Chain" laid out automatically was such a body. Groups an arrow joins still rank by its
direction hint; groups none joins are left where GraphViz puts them.
"""

from __future__ import annotations

import pytest

from src.domain.diagrams.layout.box_aliases import authored_grouping_alias
from src.infrastructure.rendering.diagram_builder import generate_puml_body
from tests.support.archimate_scenes import DIAGRAM_TYPE, SCENES, Scene, connection, entity

_DRIVER = entity("drv001", "driver", "Expanding Assurance Obligations")
_ASSESSMENT = entity("ass001", "assessment", "Assurance Cannot Keep Pace")
_OUTCOME = entity("out001", "outcome", "Assurance Findings Traceable")
_GOAL = entity("gol001", "goal", "Sustain Unity of Effort")


def _grouping(label: str, *members: str) -> dict[str, object]:
    return {"label": label, "entity-ids": list(members)}


#: Five boxes in a chain no arrow follows end to end: the third and fourth share no relation, which
#: is where the generator used to tie one box to the next.
_UNJOINED = Scene(
    "Boxes no arrow joins",
    (_DRIVER, _ASSESSMENT, _OUTCOME, _GOAL),
    (connection(_DRIVER, "influence", _ASSESSMENT), connection(_ASSESSMENT, "influence", _GOAL),
     connection(_OUTCOME, "realization", _GOAL)),
    {"authored_groupings": [
        _grouping("Forces", _DRIVER.artifact_id), _grouping("Implications", _ASSESSMENT.artifact_id),
        _grouping("Expected Outcomes", _OUTCOME.artifact_id), _grouping("Apex", _GOAL.artifact_id),
    ]},
)


def _body(scene: Scene) -> str:
    return generate_puml_body(
        scene.name, list(scene.entities), list(scene.connections), diagram_type=DIAGRAM_TYPE,
        **scene.statements,  # type: ignore[arg-type]
    )


def _hidden_edges_between_boxes(body: str) -> list[str]:
    boxes = {authored_grouping_alias(rank) for rank in range(1, 20)}
    return [line for line in body.splitlines() if "[hidden]" in line and len(boxes & set(line.split())) == 2]


def _box_count(groupings: object) -> int:
    listed = groupings if isinstance(groupings, list) else []
    return sum(1 + _box_count(grouping.get("groups")) for grouping in listed if isinstance(grouping, dict))


_GROUPED = [scene for scene in (*SCENES, _UNJOINED) if _box_count(scene.statements.get("authored_groupings")) > 1]


@pytest.mark.parametrize("scene", _GROUPED, ids=lambda scene: scene.slug)
def test_no_hidden_edge_joins_two_stated_boxes(scene: Scene) -> None:
    assert _hidden_edges_between_boxes(_body(scene)) == []


def test_boxes_an_arrow_joins_still_rank_by_its_direction() -> None:
    body = _body(_UNJOINED)

    assert f"{_DRIVER.display_alias} .down.> {_ASSESSMENT.display_alias}" in body
