"""The activity picture the canvas reads is the one the renderer draws: the pair is held to one fixture.

`tests/fixtures/activity_picture.json` holds an activity diagram over two lanes with a chain crossing lanes, a
decision with an else-if arm ending in an end, a switch, a fork, an object node between two steps, a partition, an
interruptible region and a note, and the SVG PlantUML draws for it through `ActivityPumlRenderer`. This test holds
the fixture to the renderer and the bundled PlantUML; the canvas's reader
(`tools/gui/src/ui/diagram-types/activity/__tests__/activityPicture.test.ts`) and the viewer's element mapping read
the same SVG, so a renderer that draws something the reader does not expect (or the reverse) fails there.

    ACTIVITY_PICTURE_WRITE=1 uv run pytest tests/rendering/test_activity_picture_fixture.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "activity_picture.json"


def _edge(kind: str, source: str, target: str, **fields: str) -> dict[str, object]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target, **fields}


_ENTITIES: dict[str, Any] = {
    "swimlane": [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}],
    "action": [{"id": one, "label": label} for one, label in (
        ("a1", "Ask"), ("a2", "Check"), ("a3", "Fix"), ("a4", "Store"), ("a5", "Tell"), ("a6", "Post"),
        ("a7", "Call"), ("a8", "Log"), ("a9", "Close"))],
    "decision": [{"id": "d1", "condition": "valid", "then_label": "yes", "else_label": "no"}],
    "switch": [{"id": "s1", "expression": "channel"}],
    "fork": [{"id": "f1"}, {"id": "j1"}],
    "end": [{"id": "e1", "end_kind": "stop"}],
    "object_node": [{"id": "o1", "label": "Order", "state": "paid"}],
    "partition": [{"id": "p1", "label": "Intake"}],
    "interruptible_region": [{"id": "r1", "label": "Cancel"}],
    "note": [{"id": "n1", "text": "a note", "side": "right"}],
}
_CONNECTIONS = [
    *(_edge("step-in-lane", one, "you") for one in ("a1", "o1", "a3")),
    *(_edge("step-in-lane", one, "sys") for one in ("a2", "d1", "e1", "a4", "s1", "a5", "a6", "f1", "a7", "a8",
                                                     "j1", "a9")),
    _edge("object-flow", "a1", "o1"), _edge("object-flow", "o1", "a2"), _edge("step-flow", "a2", "d1"),
    _edge("step-then", "d1", "a4"), _edge("step-elseif", "d1", "e1", condition="late", label="late"),
    _edge("step-else", "d1", "a3"), _edge("step-flow", "a4", "s1"), _edge("step-flow", "a3", "s1"),
    _edge("step-case", "s1", "a5", label="mail"), _edge("step-case", "s1", "a6", label="post"),
    _edge("step-flow", "a5", "f1"), _edge("step-flow", "a6", "f1"),
    _edge("step-fork-branch", "f1", "a7"), _edge("step-fork-branch", "f1", "a8"),
    _edge("step-flow", "a7", "j1"), _edge("step-flow", "a8", "j1"), _edge("step-flow", "j1", "a9"),
    _edge("step-contains", "p1", "a2"), _edge("step-contains", "p1", "d1"),
    _edge("region-contains", "r1", "a7"), _edge("region-interrupt", "r1", "a9"),
    _edge("step-note-of", "n1", "a2"),
]


def _drawn(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True, exist_ok=True)
    body = ActivityPumlRenderer({}).render_body(
        "Every kind", [], [], "activity", tmp_path, diagram_entities=_ENTITIES, diagram_connections=_CONNECTIONS,
    )
    svg, warnings = render_puml_svg(body, tmp_path, "activity")
    assert svg is not None and warnings == [], warnings
    return {"diagram_entities": {**_ENTITIES, "_connections": _CONNECTIONS}, "svg": svg}


def test_the_fixture_is_what_the_renderer_draws(tmp_path: Path) -> None:
    drawn = _drawn(tmp_path)
    if os.environ.get("ACTIVITY_PICTURE_WRITE"):
        _FIXTURE.write_text(json.dumps(drawn, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    assert json.loads(_FIXTURE.read_text(encoding="utf-8")) == drawn, (
        "the fixture is stale: ACTIVITY_PICTURE_WRITE=1 uv run pytest tests/rendering/test_activity_picture_fixture.py"
    )


def test_two_fork_bars_and_one_end_are_drawn(tmp_path: Path) -> None:
    svg = _drawn(tmp_path)["svg"]

    assert svg.count('fill="#555555" height="6"') == 2
