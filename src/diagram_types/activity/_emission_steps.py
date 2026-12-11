"""The lines each kind of step becomes: an action, an object node, an end, a decision, a switch.

A decision and a switch open arms, and an arm is walked by the ordinary walk — so each is handed the walk
(`Walk`) rather than importing it, which keeps `_emission` the only module that knows how a walk goes on.
A fork stays with the walk: its continuation past the join is a walk of its own.

What PlantUML's activity notation gives each kind, measured on the pinned version:

* an object node is a square-cornered box, `:Order\\n[paid]; <<object>>` — the `]` terminator of
  the notation's documentation is not accepted there and runs on into the next line;
* an end is `stop`, `kill` or `detach`; none takes a label or a link, so like a fork it carries no
  sentinel and is found on the picture by where it is drawn. Its label is set on the arrow into it
  (`-> label;`), the one text the notation draws there; an arrow straight out of an arm's opening
  carries the arm's label, which a label on the arrow replaces, so there the two are set one over the
  other. A `kill` draws no arrow and so no label;
* an else-if is `elseif (…) then (…)` between the `then` and the `else` arms; its condition carries no
  sentinel, because the decision's own `if` already draws the decision and a second sentinel would count
  it twice (W050);
* a switch is `switch (…)` / `case (…)` / `endswitch`, its expression carrying the sentinel.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from ._emission_context import EmissionContext, asked, emit_step_note, maybe_switch_lane
from ._step_graph import Arm
from ._step_links import is_lane_header, puml_text, sentinel_wrapped, user_link_suffix

#: Walking an arm from its first step: returns a join reached inside it, as the walk does.
type Walk = Callable[[str], str | None]

#: How each end is drawn; `stop` where the model states none. A detach ends only its own path, which is
#: UML's flow final — PlantUML's `end`, the circled cross; its `detach` draws nothing at all.
_END_KEYWORDS: Mapping[str, str] = {"stop": "stop", "kill": "kill", "detach": "end"}

#: The lines after which `kill` is accepted: PlantUML refuses it ("kill cannot be used here") as the
#: first thing in an arm, so there the circled cross stands for it.
_AFTER_A_STEP = (":", "endif", "endswitch", "end fork", "}", "repeat while")


def emit_action(step: dict[str, Any], step_id: str, ctx: EmissionContext, lines: list[str]) -> None:
    maybe_switch_lane(step_id, ctx, lines)
    label = puml_text(str(step.get("label") or "action"))
    lines.append(f":{sentinel_wrapped(step, label)}{user_link_suffix(step)};")
    emit_step_note(step_id, ctx, lines)


def emit_object(step: dict[str, Any], step_id: str, ctx: EmissionContext, lines: list[str]) -> None:
    """An object node, its state in brackets under its name."""
    maybe_switch_lane(step_id, ctx, lines)
    label = puml_text(str(step.get("label") or "object"))
    state = str(step.get("state") or "").strip()
    under = f"\\n[{puml_text(state)}]" if state else ""
    lines.append(f":{sentinel_wrapped(step, label)}{under}; <<object>>")
    emit_step_note(step_id, ctx, lines)


#: The line that opens an arm, and the label it gives the arm's first arrow.
_OPENS_AN_ARM = re.compile(r"^(?:if .*\) then|elseif .*\) then|else|case) \((?P<label>.*)\)$")


def _onto_the_arrow(label: str, before: str) -> str:
    """The line that sets an end's *label* on the arrow into it, under the arm's own label where the arrow
    is the first of an arm."""
    arm = _OPENS_AN_ARM.match(before)
    over = f"{arm['label']}\\n" if arm and arm["label"] not in ("", "…") else ""
    return f"-> {over}{puml_text(label)};"


def emit_end(step: dict[str, Any], step_id: str, ctx: EmissionContext, lines: list[str]) -> None:
    maybe_switch_lane(step_id, ctx, lines)
    keyword = _END_KEYWORDS.get(str(step.get("end_kind") or ""), "stop")
    before = next((line for line in reversed(lines) if not is_lane_header(line)), "")
    drawn = "end" if keyword == "kill" and not before.startswith(_AFTER_A_STEP) else keyword
    label = str(step.get("label") or "")
    if label and drawn != "kill":
        lines.append(_onto_the_arrow(label, before))
    lines.append(drawn)


def arm_label(label: str, first: str | None, ctx: EmissionContext, path: frozenset[str]) -> str:
    """A decision arm's label, naming the step it returns to when the drawing cannot show the return.

    An arm whose first step is one this walk is already inside is a back edge. Outside a `repeat` the
    notation has no arrow for it, so the walk draws nothing in the arm, and an empty arm reads as a
    dead end — the opposite of what the model declares. W048/W049 tell the author; this tells the
    reader. An arm that is empty because it goes straight to the convergence point is a forward edge
    the `endif` draws, and is not in *path*.
    """
    if not first or first not in path:
        return label
    target = ctx.graph.step_by_id.get(first) or {}
    named = asked(target) if target.get("type") == "decision" else puml_text(str(target.get("label") or first))
    return ", ".join(part for part in (label, f"back to {named}") if part)


def emit_decision(
    step: dict[str, Any], step_id: str, ctx: EmissionContext, lines: list[str], walk: Walk, path: frozenset[str],
) -> str | None:
    """`if` / `elseif` … / `else` / `endif`, each arm walked; hands back a join reached in any arm."""
    maybe_switch_lane(step_id, ctx, lines)
    then_label = puml_text(str(step.get("then_label") or ""))
    else_label = puml_text(str(step.get("else_label") or ""))
    # Before the `if`, never inside the then-branch. A note emitted after `then (...)` sits in a
    # branch, and a branch that switches lane renders the note once per lane — so a note on a
    # decision appeared twice while a note on an action appeared once. Measured on a minimal
    # two-lane diagram: inside-branch 2, floating-inside-branch 2, before-the-if 1.
    emit_step_note(step_id, ctx, lines)
    then_first = ctx.graph.then_target.get(step_id)
    else_first = ctx.graph.else_target.get(step_id)
    lines.append(
        f"if ({sentinel_wrapped(step, asked(step))}{user_link_suffix(step)}) "
        f"then ({arm_label(then_label, then_first, ctx, path)})"
    )
    reached = [walk(then_first) if then_first else None]
    for arm in ctx.graph.elseif_arms.get(step_id, ()):
        label = arm_label(puml_text(arm.label or ""), arm.target, ctx, path)
        lines.append(f"elseif ({asked({'condition': arm.condition})}) then ({label})")
        reached.append(walk(arm.target))
    lines.append(f"else ({arm_label(else_label, else_first, ctx, path)})")
    reached.append(walk(else_first) if else_first else None)
    lines.append("endif")
    return next((join for join in reached if join is not None), None)


def emit_switch(
    step: dict[str, Any], step_id: str, ctx: EmissionContext, lines: list[str], walk: Walk,
) -> str | None:
    """`switch (expression?)`, a `case` per arm with its arm walked, `endswitch`.

    A case that leaves the switch's lane is drawn by the pinned PlantUML twice — once where it belongs
    and once, unconnected, in the lane it left (measured: a two-case switch whose second case changes
    lane drew both cases' actions a second time). So a switch any of whose cases starts in another lane
    is drawn as the same question asked down an `if` / `elseif` / `else` chain, one arm per case.
    """
    maybe_switch_lane(step_id, ctx, lines)
    emit_step_note(step_id, ctx, lines)
    cases = tuple(ctx.graph.case_arms.get(step_id, ()))
    question = f"{sentinel_wrapped(step, asked(step, 'expression'))}{user_link_suffix(step)}"
    lane = ctx.lanes.index.get(step_id)
    if len(cases) > 1 and any(ctx.lanes.index.get(arm.target, lane) != lane for arm in cases):
        return _cases_as_ifs(step, cases, question, lines, walk)
    lines.append(f"switch ({question})")
    reached: list[str | None] = []
    for arm in cases:
        lines.append(f"case ({puml_text(arm.label or '…')})")
        reached.append(walk(arm.target))
    lines.append("endswitch")
    return next((join for join in reached if join is not None), None)


def _cases_as_ifs(
    step: Mapping[str, Any], cases: tuple[Arm, ...], question: str, lines: list[str], walk: Walk,
) -> str | None:
    first, *middle, last = cases
    lines.append(f"if ({question}) then ({puml_text(first.label or '…')})")
    reached = [walk(first.target)]
    for arm in middle:
        lines.append(f"elseif ({asked(step, 'expression')}) then ({puml_text(arm.label or '…')})")
        reached.append(walk(arm.target))
    lines.append(f"else ({puml_text(last.label or '…')})")
    reached.append(walk(last.target))
    lines.append("endif")
    return next((join for join in reached if join is not None), None)
