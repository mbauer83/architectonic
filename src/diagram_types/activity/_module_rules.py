"""The activity rules the drawing decides (W049, W050), asked once for the verifier and the canvas alike.

The verifier's contributions read a stored diagram's frontmatter and body; a canvas session's content is judged by
the module rules its structure declares (CC-B7: the session's dry run returns their findings, never a copy of them
in the browser). Both ask the functions here, over the same declarations and the same drawing, so a rule cannot
say one thing on the canvas and another in the verifier — and both carry the same words.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.domain.diagrams.structure.content import DiagramContent, stored_connections, stored_entities
from src.domain.diagrams.structure.declaration import ModuleRuleViolation

from ._step_cycles import cycles_of
from ._step_graph import STEP_KEYS, entry_step, graph_from_declarations, lane_of_step
from ._step_links import drawn_step_counts

#: The connection types by which control arrives at a step. `step-in-lane` and `step-note-of` are
#: absent because neither carries control: a lane assignment says where a step is drawn and a note
#: says what annotates it.
ARRIVING_TYPES = ("step-flow", "step-then", "step-else", "step-elseif", "step-case", "step-fork-branch",
                  "object-flow", "region-interrupt")


def unexpressed_returns(
    entities: Mapping[str, Any], connections: list[dict[str, Any]],
) -> Iterator[ModuleRuleViolation]:
    """W049: each returning flow the structured forms cannot express, with the renderer's own reason.

    The same entry the renderer walks from: which step a cycle is *entered* at is a choice, and a different choice
    can turn a drawable loop into a refused one.
    """
    graph = graph_from_declarations(dict(entities), connections)
    if not graph.step_by_id:
        return
    _loops, refused = cycles_of(graph, lane_of_step(connections), start=entry_step(graph))
    for cycle in refused:
        yield tuple(cycle.steps), (
            f"Steps {', '.join(cycle.steps)} form a returning flow the drawing cannot express: {cycle.reason}. "
            f"It is drawn as though the flow falls through instead, which is the opposite of what is declared.")


def arrivals_per_step(connections: list[dict[str, Any]]) -> dict[str, int]:
    """How many ways the model gives control into each step."""
    counts: dict[str, int] = {}
    for item in connections:
        target = str(item.get("target") or "")
        if item.get("conn_type") in ARRIVING_TYPES and target:
            counts[target] = counts.get(target, 0) + 1
    return counts


def overdrawn_steps(
    entities: Mapping[str, Any], connections: list[dict[str, Any]], body: str,
) -> Iterator[ModuleRuleViolation]:
    """W050: each step the drawing draws more often than the model gives it ways in (at least once)."""
    declared = {str(step.get("id")) for key in STEP_KEYS for step in (entities.get(key) or [])
                if isinstance(step, dict) and step.get("id")}
    arrivals = arrivals_per_step(connections)
    drawn = drawn_step_counts(body)
    for step_id in sorted(declared):
        times = drawn.get(step_id, 0)
        allowed = max(arrivals.get(step_id, 0), 1)
        if times > allowed:
            yield (step_id,), (
                f"Step '{step_id}' is drawn {times} times and the model reaches it {allowed} "
                f"{'way' if allowed == 1 else 'ways'}. A step is drawn once per arrival the drawing "
                f"cannot converge; more than that means a block was inlined per arrival, so its whole "
                f"contents repeat. Give the arrivals one convergence point, or take the shared steps "
                f"out of the block.")


def _declarations(content: DiagramContent) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return stored_entities(content), [one for one in stored_connections(content) if isinstance(one, dict)]


def session_unexpressed_returns(content: DiagramContent) -> Iterator[ModuleRuleViolation]:
    """W049 over a canvas session's content."""
    return unexpressed_returns(*_declarations(content))


def session_overdrawn_steps(content: DiagramContent) -> Iterator[ModuleRuleViolation]:
    """W050 over a canvas session's content, as the renderer draws it."""

    entities, connections = _declarations(content)
    body = ActivityPumlRenderer({}).render_body("session", [], [], "activity", Path("."),
                                                diagram_entities=entities, diagram_connections=connections)
    return overdrawn_steps(entities, connections, body)
