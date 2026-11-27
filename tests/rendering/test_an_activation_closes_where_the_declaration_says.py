"""An activation is drawn opening and closing at the messages the sequence declaration says it does.

The round trip for Q4. The declaration (`paired_markers`) says `activate_target` opens an activation
on the receiver and `deactivate_source` closes the one the *sender* is in; the renderer writes them
as PlantUML's `++` and `--`; PlantUML draws the bars. This reads the bars back from the picture and
holds them equal to what the declaration predicts — over message sequences the declaration permits,
not over one fixture. The flag was called `deactivate_target` while `--` closed the sender's
activation; under that reading, or with the renderer ignoring the renamed flag, a bar the
declaration closes runs to the foot of the diagram and this fails.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from src.diagram_types.sequence import module as sequence
from src.diagram_types.sequence.renderer import SequencePumlRenderer
from src.domain.diagrams.structure.content import diagram_content
from src.domain.diagrams.structure.evaluation import findings


def _plantuml_available() -> bool:
    from src.application.verification.artifact_verifier_syntax import find_plantuml_jar  # noqa: PLC0415

    return find_plantuml_jar() is not None


pytestmark = pytest.mark.skipif(not _plantuml_available(), reason="plantuml.jar not found")

_LIFELINES = ("a", "b", "c")
_BAR = re.compile(r'<g><title>([^<]*)</title><rect fill="#FFFFFF" height="([\d.]+)"[^>]*y="([\d.]+)"/></g>')
_MESSAGE_LINE = re.compile(r'<g class="message"[^>]*>.*?<line [^>]*y1="([\d.]+)"', re.S)


def _svg(body: str) -> str:
    from src.infrastructure.rendering.puml_runtime import render_puml_svg  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
        svg, warnings = render_puml_svg(body, root, "sequence")
        assert svg is not None, warnings
        return svg


def _closing_only_what_is_open(raw: list[tuple[str, str, bool, bool]]) -> list[tuple[str, str, bool, bool]]:
    """The messages with a close kept only where the sender has an activation open — what the
    declaration permits (E439 refuses the rest), so every example is one a write could store."""
    depth = dict.fromkeys(_LIFELINES, 0)
    kept: list[tuple[str, str, bool, bool]] = []
    for sender, receiver, opens, closes in raw:
        closing = closes and depth[sender] > 0
        depth[sender] -= closing
        depth[receiver] += opens
        kept.append((sender, receiver, opens, closing))
    return kept


_messages = st.lists(
    st.tuples(st.sampled_from(_LIFELINES), st.sampled_from(_LIFELINES), st.booleans(), st.booleans())
    .filter(lambda m: m[0] != m[1]),
    min_size=1, max_size=5,
).map(_closing_only_what_is_open)


def _declared_bars(messages: list[tuple[str, str, bool, bool]]) -> set[tuple[str, int, int | None]]:
    """(lifeline, opening message, closing message or None) as the declaration reads the flags."""
    open_bars: dict[str, list[int]] = {}
    bars: set[tuple[str, int, int | None]] = set()
    for index, (sender, receiver, opens, closes) in enumerate(messages):
        if closes:
            bars.add((sender, open_bars[sender].pop(), index))
        if opens:
            open_bars.setdefault(receiver, []).append(index)
    return bars | {(lifeline, start, None) for lifeline, starts in open_bars.items() for start in starts}


def _drawn_bars(svg: str, count: int) -> set[tuple[str, int, int | None]]:
    message_y = [float(y) for y in _MESSAGE_LINE.findall(svg)]
    assert len(message_y) == count

    def nearest(y: float) -> int | None:
        index = min(range(count), key=lambda i: abs(message_y[i] - y))
        return index if abs(message_y[index] - y) < 1.5 else None  # noqa: PLR2004 - PlantUML's rounding

    return {
        (title.lower(), nearest(float(top)) or 0, nearest(float(top) + float(height)))
        for title, height, top in _BAR.findall(svg)
    }


@settings(max_examples=12, deadline=None)
@example([("a", "b", True, False), ("b", "a", False, True)])
@example([("a", "b", True, False), ("b", "c", True, False), ("c", "b", True, True), ("b", "a", False, True)])
@given(_messages)
def test_the_bars_drawn_are_the_activations_declared(messages: list[tuple[str, str, bool, bool]]) -> None:
    entities = {
        "lifeline": [{"id": lifeline, "label": lifeline.upper()} for lifeline in _LIFELINES],
        "message": [
            {"id": f"m{i}", "label": f"m{i}", "arrow": "sync", "activate_target": opens, "deactivate_source": closes}
            for i, (_s, _r, opens, closes) in enumerate(messages)
        ],
    }
    connections = [
        {"id": f"m{i}-{end}", "conn_type": end, "source": f"m{i}", "target": lifeline}
        for i, (sender, receiver, _o, _c) in enumerate(messages)
        for end, lifeline in (("seq-from", sender), ("seq-to", receiver))
    ]
    stated = findings(diagram_content(entities, connections), sequence.structure)
    assert not any(finding.code == "E439" for finding in stated)

    body = SequencePumlRenderer({}).render_body(
        "Flow", [], [], "sequence", Path("/tmp"), diagram_entities=entities, diagram_connections=connections,
    )

    assert _drawn_bars(_svg(body), len(messages)) == _declared_bars(messages)
