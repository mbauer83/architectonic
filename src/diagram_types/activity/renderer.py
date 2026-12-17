"""Activity diagram PUML renderer — graph-based, PlantUML Activity v2 (beta) syntax.

diagram_entities keys (entity type → flat list of items):
  swimlane:  [{id, label, entity_id?}]
  action:    [{id, label?, link?, entity_id?}]
  decision:  [{id, condition, then_label, else_label, entity_id?}]
  fork:      [{id, entity_id?}]
  switch:    [{id, expression}]
  end:       [{id, end_kind}]               stop / kill / detach
  object_node: [{id, label, state?}]
  partition: [{id, label?}]                 a grouping of consecutive steps
  interruptible_region: [{id, label?}]      a grouping an event interrupts
  note:      [{id, text, side?}]

diagram_connections encodes all structure as local-ID connections:
  step-flow:        source → target  (sequential flow between steps / top-level ordering)
  step-then:        decision → first step of then-branch
  step-elseif:      decision → first step of an else-if arm, with its condition and label
  step-else:        decision → first step of else-branch
  step-case:        switch → first step of a case, with its label
  step-fork-branch: fork → first step of each parallel branch (one conn per branch)
  object-flow:      step → object node → step
  step-contains:    partition → each step it groups
  region-contains:  region → each step it groups; region-interrupt: region → where the flow goes on
  step-in-lane:     step → swimlane
  step-note-of:     note → step

This module builds the indices and the preamble; `_emission` walks the graph and emits the body.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from src.domain.diagrams.rendering_options import RenderingChoices
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.ontology_protocol import DiagramRendererReferences
from src.infrastructure.rendering.puml_label_wrapping import label_wrap_skinparams
from src.infrastructure.rendering.puml_safety import (
    configured_puml_size_warning_threshold,
    warn_when_puml_exceeds_threshold,
)

from ._emission import (
    EmissionContext,
    LaneCursor,
    Swimlanes,
    emit_from,
    emit_orphans,
)
from ._groupings import groupings_from_declarations
from ._step_cycles import cycles_of
from ._step_graph import branch_owned, entry_step, graph_from_declarations, lane_of_step
from ._step_links import lane_header, puml_text

#: The lines an end step becomes (`_emission_steps`): a body ending on one needs no closing `stop`.
_ENDING_LINES = frozenset({"stop", "kill", "end"})

#: How each line that starts or ends a flow is drawn, and what the ontology calls it: `start` the filled
#: dot every flow opens with, then the ends (`_emission_steps`), a detach being UML's flow final. `kill`
#: is absent because the pinned PlantUML draws nothing for it: its path simply stops.
FLOW_MARKS: Mapping[str, tuple[str, str]] = {
    "start": ("●", "start"),
    "stop": ("◉", "stop"),
    "end": ("⊗", "detach"),
}


def flow_marks_drawn(body: str) -> frozenset[str]:
    """Which of `FLOW_MARKS`' lines *body* draws — a body this renderer wrote, read for its own lines.

    Read from the body because only the walk knows whether a flow ran on to a closing `stop` or ended on
    an end of its own, and a `kill` with no step before it is drawn as the flow final.
    """
    return frozenset({line.strip() for line in body.splitlines()} & FLOW_MARKS.keys())


class ActivityPumlRenderer:
    def __init__(self, config: Mapping[str, Any]) -> None:
        self._config = dict(config)

    def render_body(
        self,
        name: str,
        entities: Sequence[EntityRecord],
        connections: Sequence[ConnectionRecord],
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
        rendering_options: RenderingChoices | None = None,
    ) -> str:
        del diagram_type, entities, connections, repo_root
        diagram_name = re.sub(r"[^a-zA-Z0-9_-]", "-", name.lower()).strip("-") or "activity"
        kd = diagram_entities or {}
        kcs = diagram_connections or []

        graph = graph_from_declarations(kd, kcs)
        owned = branch_owned(graph)

        lanes = _read_lanes(kd)
        lane_index = lane_of_step(kcs)

        root_id = entry_step(graph)
        initial_lane_id = lane_index.get(root_id) if root_id else None
        if initial_lane_id is None and lanes:
            initial_lane_id = lanes[0]["id"]

        lane_map = {lane["id"]: lane for lane in lanes}
        ctx = EmissionContext(
            graph=graph,
            lanes=Swimlanes(
                index=lane_index,
                by_id=lane_map,
                declared=bool(lanes),
                cursor=LaneCursor(current=initial_lane_id),
            ),
            notes=_build_notes_index(kd, kcs),
            # Computed here because the root is this function's choice, and which step a cycle is
            # entered at *is* that choice — `_find_root`'s own docstring says so. Keyed by header so
            # the walk can ask "does a loop open here" without carrying a list.
            loops={loop.header: loop for loop in cycles_of(graph, lane_index, start=root_id)[0]},
            groups=groupings_from_declarations(kd, kcs, graph.step_by_id),
        )
        body_lines: list[str] = []
        drawn: set[str] = set()
        if root_id:
            emit_from(root_id, ctx, body_lines, drawn)
        from_the_root = len(body_lines)
        # Whenever steps remain, not only when there was no root: a diagram may declare two chains
        # with no edge between them, and both are declared, so both are drawn.
        emit_orphans(owned, ctx, body_lines, drawn)

        lines: list[str] = [
            f"@startuml {diagram_name}",
            # Sentinel arch:// links wrap the step labels themselves (see _step_links) —
            # style hyperlinks as plain text so the anchor is invisible, not blue/underlined.
            "skinparam hyperlinkColor #252327",
            "skinparam hyperlinkUnderline false",
            # A swimlane is exactly as wide as its widest unwrapped label, so without this a diagram
            # grows sideways with every added lane and every sentence-long step, and a three-lane
            # activity renders as a landscape strip nobody can read. Wrapping trades width for
            # height, which a page has more of. Measured on a two-lane, thirteen-step diagram:
            # 2247x804 unwrapped against 1304x965 at 180 — 42% narrower.
            *label_wrap_skinparams(self._config),
            f"title {puml_text(name)}",
            "",
        ]
        lines.extend(_lane_declarations(lanes, initial_lane_id))
        lines.append("start")
        lines.append("")
        lines.extend(body_lines)
        lines.append("")
        # A flow whose last step is an end has ended there; a second `stop` would hang below it. So has
        # one whose every path ended inside a decision's arms: its last line is an `endif` nothing leaves,
        # and a `stop` below that is drawn as a circle no arrow reaches (measured). A loop in an arm does
        # not change that: the way round comes back, and the way out is asked in turn.
        ended = bool(body_lines) and (body_lines[-1] in _ENDING_LINES or (
            len(body_lines) == from_the_root and graph.nothing_runs_out(root_id)))
        if not ended:
            lines.append("stop")
        lines.append("@enduml")

        body = "\n".join(lines)
        threshold = configured_puml_size_warning_threshold(self._config)
        warn_when_puml_exceeds_threshold(body, threshold=threshold)
        return body

    def inject_includes(self, body: str, repo_root: Path) -> str:
        del repo_root
        return body

    def collect_references(
        self,
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
        bindings: list[dict[str, object]] | None = None,
    ) -> DiagramRendererReferences:
        del diagram_type, repo_root, diagram_entities, diagram_connections
        entity_ids: list[str] = []
        conn_ids: list[str] = []
        for b in (bindings or []):
            if not isinstance(b, dict):
                continue
            target = b.get("target")
            if not isinstance(target, dict):
                continue
            eid = target.get("entity_id")
            cid = target.get("connection_id")
            if eid and str(eid) not in entity_ids:
                entity_ids.append(str(eid))
            if cid and str(cid) not in conn_ids:
                conn_ids.append(str(cid))
        return DiagramRendererReferences(entity_ids=tuple(entity_ids), connection_ids=tuple(conn_ids))


def _lane_declarations(lanes: list[dict[str, Any]], initial_lane_id: str | None) -> list[str]:
    """Every lane's header in array order, then the one the flow starts in.

    PlantUML orders swimlane columns by first mention, so declaring only the starting lane left the
    columns in the order the walk happened to reach them, and the lane array could not reorder them
    (plan A14). Declaring them all first puts them in array order and draws a lane no step is in yet;
    naming the starting lane again makes it the current one (measured on the pinned PlantUML,
    `|Bee| |Ant| |Cat| |Ant| start` gives columns Bee, Ant, Cat with the flow starting in Ant).
    """
    headers = [lane_header(lane) for lane in lanes]
    starting = next((lane for lane in lanes if lane["id"] == initial_lane_id), None)
    if starting is None or lanes[-1] is starting:
        return headers
    return [*headers, lane_header(starting)]


# ── Index builders ────────────────────────────────────────────────────────────


def _build_notes_index(
    kd: Mapping[str, object], kcs: list[dict[str, object]]
) -> dict[str, dict[str, Any]]:
    raw_notes = kd.get("note")
    if not isinstance(raw_notes, list) or not raw_notes:
        return {}
    note_by_id = {str(n["id"]): n for n in raw_notes if isinstance(n, dict) and n.get("id")}
    return {
        str(kc["target"]): note_by_id[str(kc["source"])]
        for kc in kcs
        if isinstance(kc, dict) and kc.get("conn_type") == "step-note-of"
        and str(kc.get("source") or "") in note_by_id and kc.get("target")
    }


def _read_lanes(kd: Mapping[str, object]) -> list[dict[str, Any]]:
    raw = kd.get("swimlane")
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict) and item.get("id")]
