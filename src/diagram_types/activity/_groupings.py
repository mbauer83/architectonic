"""The groupings an activity draws around runs of its steps: partitions and interruptible regions.

A partition groups consecutive steps (UML 2.5.1 §15.6; owner decision on finding 8) and an interruptible
region groups the steps an event may interrupt. Neither is a step — no flow starts or ends at one — so the
walk does not reach them: it reaches their **steps**, and opens a grouping at the first of them it meets
and closes it at the first step past them. Each names its steps itself (`step-contains`,
`region-contains`), which is what lets a step say which groupings it is inside without a second graph.

PlantUML draws both as a titled box (`partition "…" { … }`, `group "…" { … }`); its activity notation has
no interrupting edge, so a region says in its title where the flow goes when it is interrupted.

**The walk is recursive, and a box may only close where it opened.** An arm walked inside a decision
that sits in a partition reaches steps of that same partition: re-opening it there would nest the
partition in itself, and closing it at the arm's end would close it in the middle of an `if`. So each
level of the walk opens and closes only the groupings above the depth it started at (`base`); those
below are open whatever it meets.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ._step_links import puml_text, sentinel_wrapped

#: The groupings, outermost first, and the connection each names its steps by.
_GROUPING_KINDS: tuple[tuple[str, str], ...] = (("partition", "step-contains"),
                                                ("interruptible_region", "region-contains"))


@dataclass
class Groupings:
    """Which groupings each step is inside, the line that opens each, and those open now."""

    of_step: Mapping[str, tuple[str, ...]]
    opening: Mapping[str, str]
    open: list[str] = field(default_factory=list)

    def enter(self, step_id: str, base: int, lines: list[str]) -> None:
        """Open what *step_id* is inside and close what it is not — above *base* only."""
        wanted = [group for group in self.of_step.get(step_id, ()) if group not in self.open[:base]]
        own = self.open[base:]
        kept = 0
        while kept < min(len(own), len(wanted)) and own[kept] == wanted[kept]:
            kept += 1
        self.close_to(base + kept, lines)
        for group in wanted[kept:]:
            lines.append(self.opening[group])
            self.open.append(group)

    def close_to(self, depth: int, lines: list[str]) -> None:
        """Close every grouping opened above *depth*, innermost first."""
        while len(self.open) > depth:
            self.open.pop()
            lines.append("}")


def groupings_from_declarations(
    diagram_entities: Mapping[str, object],
    diagram_connections: Sequence[Mapping[str, object]],
    step_by_id: Mapping[str, Mapping[str, Any]],
) -> Groupings:
    """The partitions and regions one diagram declares, read off its entities and connections."""
    of_step: dict[str, list[str]] = {}
    opening: dict[str, str] = {}
    for kind, connection in _GROUPING_KINDS:
        for grouping in _items(diagram_entities, kind):
            group_id = str(grouping["id"])
            opening[group_id] = _opening_line(kind, grouping, diagram_connections, step_by_id)
            for kc in diagram_connections:
                if kc.get("conn_type") == connection and str(kc.get("source") or "") == group_id and kc.get("target"):
                    of_step.setdefault(str(kc["target"]), []).append(group_id)
    return Groupings(of_step={step: tuple(groups) for step, groups in of_step.items()}, opening=opening)


def _items(diagram_entities: Mapping[str, object], kind: str) -> list[dict[str, Any]]:
    raw = diagram_entities.get(kind)
    return [item for item in raw if isinstance(item, dict) and item.get("id")] if isinstance(raw, list) else []


def _opening_line(
    kind: str,
    grouping: Mapping[str, Any],
    diagram_connections: Sequence[Mapping[str, object]],
    step_by_id: Mapping[str, Mapping[str, Any]],
) -> str:
    """`partition "Label" {`, or for a region `group "Event — interrupted: on to Step" {`.

    The title carries the grouping's sentinel, as a step's label does, so the viewer and the canvas can
    find the box by the link PlantUML draws on its title.
    """
    if kind == "partition":
        label = puml_text(str(grouping.get("label") or "Partition"))
        return f'partition "{sentinel_wrapped(dict(grouping), label)}" {{'
    event = puml_text(str(grouping.get("label") or "Interruptible region"))
    onward = next((
        step_by_id.get(str(kc.get("target") or ""))
        for kc in diagram_connections
        if kc.get("conn_type") == "region-interrupt" and str(kc.get("source") or "") == str(grouping["id"])
    ), None)
    then = f" — interrupted: on to {puml_text(str(onward.get('label') or onward.get('id')))}" if onward else ""
    return f'group "{sentinel_wrapped(dict(grouping), f"{event}{then}")}" {{'
