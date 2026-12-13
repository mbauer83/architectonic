"""The layout block reads what the diagram editor writes, and refuses what the editor reaches before it writes it.

`tests/fixtures/layout_geometry/written.json` pairs each route the editor can reach — bends and offsets from
PlantUML's fractional picture and from the pointer at any zoom — with the route it writes. The editor's half
(`writtenLayout.test.ts`) holds the writer to turning one into the other; this half holds the reader to the
pair: every `written` is read and written back unchanged, every `reached` is refused. The editor once saved a
`reached` and the save was refused for it, and every later save of that session with it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.domain.diagrams.layout.layout_block import MalformedLayout, layout_as_written, read_layout

_CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "layout_geometry" / "written.json").read_text(encoding="utf-8")
)["routes"]
_KEY = "APP@1.a---APP@2.b@@archimate-serving"


@pytest.mark.parametrize("case", _CASES, ids=[case["name"] for case in _CASES])
def test_what_the_editor_writes_is_read_and_written_back_unchanged(case: dict[str, object]) -> None:
    block = {"relations": {_KEY: case["written"]}}

    assert layout_as_written(read_layout(block)) == block


@pytest.mark.parametrize("case", _CASES, ids=[case["name"] for case in _CASES])
def test_what_the_editor_reaches_before_it_writes_is_refused(case: dict[str, object]) -> None:
    with pytest.raises(MalformedLayout):
        read_layout({"relations": {_KEY: case["reached"]}})
