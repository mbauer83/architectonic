"""The sequence picture the canvas reads is the one the renderer draws: the pair is held to one fixture.

`tests/fixtures/sequence_picture.json` holds a sequence diagram with every message sort the ontology declares —
and one message missing an end, which draws no arrow — nested fragments, a reference, two notes and a box around
two lifelines, and the SVG PlantUML draws for it through `SequencePumlRenderer`. This test holds the fixture to the
renderer and the bundled PlantUML; the canvas's reader
(`tools/gui/src/ui/diagram-types/sequence/__tests__/sequencePicture.test.ts`) and the viewer's element mapping read
the same SVG, so a renderer that draws something the reader does not expect (or the reverse) fails there.

    SEQUENCE_PICTURE_WRITE=1 uv run pytest tests/rendering/test_sequence_picture_fixture.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.sequence.renderer import SequencePumlRenderer
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sequence_picture.json"


def _ends(message: str, source: str | None, target: str | None) -> list[dict[str, object]]:
    return [
        *([{"id": f"{message}f", "conn_type": "seq-from", "source": message, "target": source}] if source else []),
        *([{"id": f"{message}t", "conn_type": "seq-to", "source": message, "target": target}] if target else []),
    ]


_ENTITIES: dict[str, Any] = {
    "lifeline": [{"id": "a", "label": "Author", "participant_type": "actor"}, {"id": "b", "label": "Write Surface"},
                 {"id": "c", "label": "Store", "participant_type": "database"}],
    "message": [
        {"id": "m1", "label": "create", "activate_target": True},
        {"id": "m2", "label": "check", "arrow": "self"},
        {"id": "m3", "label": "persist", "arrow": "async"},
        {"id": "m4", "label": "stored", "arrow": "return"},
        {"id": "m5", "label": "half", "arrow": "sync"},
        {"id": "m6", "label": "dropped", "arrow": "lost"},
        {"id": "m7", "label": "arrived", "arrow": "found"},
        {"id": "m8", "label": "ok", "arrow": "reply"},
    ],
    "note": [{"id": "n2", "text": "seen", "placement": "over", "lifeline_ids": ["a", "b"], "after_message_id": "m7"},
             {"id": "n1", "text": "validated", "lifeline_ids": ["b"], "after_message_id": "m2"}],
    "divider": [{"id": "d1", "label": "Later", "after_message_id": "m4"}],
    "grouping": [
        {"id": "g2", "kind": "loop", "operands": [{"guard": "each", "start_message_id": "m2", "end_message_id": "m2"}]},
        {"id": "g1", "kind": "alt", "operands": [{"guard": "fresh", "start_message_id": "m1", "end_message_id": "m2"},
                                                 {"guard": "else", "start_message_id": "m3", "end_message_id": "m3"}]},
    ],
    "participant_box": [{"id": "x1", "label": "Front", "first_lifeline_id": "a", "last_lifeline_id": "b"}],
    "interaction_use": [{"id": "r1", "label": "Stage a change", "lifeline_ids": ["b", "c"], "after_message_id": "m5"}],
}
_CONNECTIONS = [*_ends("m1", "a", "b"), *_ends("m2", "b", "b"), *_ends("m3", "b", "c"), *_ends("m5", "a", None),
                *_ends("m6", "b", None), *_ends("m7", None, "c"), *_ends("m8", "b", "a")]


def _drawn(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True, exist_ok=True)
    body = SequencePumlRenderer({}).render_body(
        "Every sort", [], [], "sequence", tmp_path, diagram_entities=_ENTITIES, diagram_connections=_CONNECTIONS,
    )
    svg, warnings = render_puml_svg(body, tmp_path, "sequence")
    assert svg is not None, warnings
    return {"diagram_entities": {**_ENTITIES, "_connections": _CONNECTIONS}, "svg": svg}


def test_the_fixture_is_what_the_renderer_draws(tmp_path: Path) -> None:
    drawn = _drawn(tmp_path)
    if os.environ.get("SEQUENCE_PICTURE_WRITE"):
        _FIXTURE.write_text(json.dumps(drawn, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    assert json.loads(_FIXTURE.read_text(encoding="utf-8")) == drawn, (
        "the fixture is stale: SEQUENCE_PICTURE_WRITE=1 uv run pytest tests/rendering/test_sequence_picture_fixture.py"
    )


def test_every_message_but_the_one_missing_an_end_draws_an_arrow(tmp_path: Path) -> None:
    svg = _drawn(tmp_path)["svg"]

    assert svg.count('class="message"') == len(_ENTITIES["message"]) - 1
