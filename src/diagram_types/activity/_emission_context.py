"""What the activity emission walk reads and the one thing it mutates, and the lines every step shares.

Split from `_emission` so the walk (`_emission`) and the lines each kind of step becomes
(`_emission_steps`) read one context without importing each other: the walk calls the steps, and a step
that opens arms calls back into the walk through the function it is handed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ._groupings import Groupings
from ._step_cycles import Loop
from ._step_graph import StepGraph
from ._step_links import lane_header, puml_text


@dataclass
class LaneCursor:
    """Which swimlane the emission is currently in — the only thing the walk mutates."""

    current: str | None


@dataclass(frozen=True)
class Swimlanes:
    """The lane a step belongs to, the lanes themselves, and where the emission stands."""

    index: Mapping[str, str]
    by_id: Mapping[str, dict[str, Any]]
    declared: bool
    cursor: LaneCursor


@dataclass(frozen=True)
class EmissionContext:
    """Everything the walk reads. Passed whole so no emission function grows a parameter list."""

    graph: StepGraph
    lanes: Swimlanes
    notes: Mapping[str, dict[str, Any]]
    #: The drawable loops of this graph, keyed by the step each one opens at. Computed once by the
    #: renderer with the root it chose, because which step a cycle is entered at is that choice.
    loops: Mapping[str, Loop] = field(default_factory=dict)
    #: The partitions and regions around runs of steps, and which of them are open as the walk stands.
    groups: Groupings = field(default_factory=lambda: Groupings(of_step={}, opening={}))
    #: The ends drawn in the lane their arm is in rather than their own (`_emission_steps.emit_decision`
    #: says when): gathered by the walk as it meets them, like the lane it stands in.
    kept_in_the_arm: set[str] = field(default_factory=set)


def maybe_switch_lane(step_id: str, ctx: EmissionContext, lines: list[str]) -> None:
    lanes = ctx.lanes
    lane_id = lanes.index.get(step_id)
    if not lane_id:
        if lanes.declared and step_id:
            lines.append(f"' WARNING: step '{step_id}' has no step-in-lane connection")
        return
    if lane_id == lanes.cursor.current:
        return
    lane = lanes.by_id.get(lane_id)
    if lane:
        lines.append(lane_header(lane))
        lanes.cursor.current = lane_id


def step_note_lines(step_id: str, ctx: EmissionContext, *, floating: bool = False) -> list[str]:
    """The lines of the note on *step_id*, none where it has no note or the note no text.

    A plain note is attached by the notation to the step written before it; a *floating* one is set
    beside that place and attached to nothing.
    """
    note = ctx.notes.get(step_id)
    text = str(note.get("text") or "") if note else ""
    if not note or not text:
        return []
    side = str(note.get("side") or "right")
    opening = f"{'floating ' if floating else ''}note {side if side in ('left', 'right') else 'right'}"
    if "\n" in text:
        return [opening, *(puml_text(note_line) for note_line in text.split("\n")), "end note"]
    return [f"{opening}: {puml_text(text)}"]


def emit_step_note(step_id: str, ctx: EmissionContext, lines: list[str]) -> None:
    lines.extend(step_note_lines(step_id, ctx))


def asked(step: Mapping[str, Any], field_name: str = "condition") -> str:
    """A decision's condition as the question its diamond asks — with exactly one question mark.

    The mark was appended unconditionally, so a condition authored as a question ("does the model
    already hold this?") rendered "…this??", and a decision with no condition at all rendered "??"
    (B87). A condition is often written either way, so the diamond asks it once whichever way it came.
    A switch asks its `expression` the same way.
    """
    text = str(step.get(field_name) or "").strip()
    return puml_text(text if text.endswith("?") else f"{text}?")
