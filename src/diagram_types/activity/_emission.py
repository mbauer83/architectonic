"""The activity emission walk — the declared step graph turned into PlantUML activity lines.

Split out of ``renderer.py``, which had grown past the project's LoC limit. The renderer builds
the indices and the preamble; this module walks the graph and appends the body lines. The walk's
one piece of mutable state is which swimlane it is currently in, which is why `LaneCursor` exists
and nothing else here is mutable.

**Where a convergent step is drawn.** A step more than one branch reaches has exactly one right
placement, and which one depends on the shape:

* every arm of a decision reaches it, and no path out of the decision escapes it — it is drawn once
  after that decision's `endif`, and each arm stops where it arrives (`_convergence_point`);
* the same for a fork's branches, drawn once past `end fork`, whether or not the model declares a
  join step for them to meet at;
* the arrivals sit at different nesting depths and neither escapes the other — nothing structured
  covers exactly those paths, so the step is **drawn in each branch that arrives at it**, along with
  whatever follows it there.

Post-dominance, not mere reachability, is what separates the first two from the third. A step both
arms *can* reach may still be escaped by a path through one of them, and hoisting it past the
`endif` would then put it on a path that never had it.

Convergence itself is `_step_graph`'s question, not this module's.

**Why the third case duplicates.** Two alternatives were tried and both are worse. `label` / `goto`
would state the arrival directly, and on the pinned PlantUML 1.2026.3 both are accepted and then
ignored — a backward `goto` draws an arrow to the following node, and inside a branch it leaves a
dangling arrowhead. A flowchart connector pair renders correctly and is unreadable here: it puts an
unlabelled circle in a viewer where every element is expected to be clickable and to resolve to the
artifact it stands for, and the circle resolves to nothing. A second drawing of the step carries the
same `arch://` sentinel as the first, so both are selectable and both resolve to one artifact, which
is what a reader of this diagram needs.

**What stops that from multiplying.** The walk carries the chain of steps it is currently inside, and
a step already on that chain ends the walk instead of being drawn again — so a back edge closes
rather than recurring. Duplication is therefore bounded by the number of branches that arrive at a
step from outside, which is the number of times a reader would expect to see it.

**A cycle is drawn as a `repeat`, not closed silently.** Ending the walk at the returning step left a
picture that said the flow falls straight through — the opposite of what the model declared, with
every step present so no coverage rule noticed. Where `_step_graph` recognises a drawable loop, the
walk emits `repeat` / `backward:` / `repeat while (…) is (…) not (…)` and carries on from the exit.
The condition is *consumed* by the `repeat while` line, so it is marked drawn and never also emitted
as an `if`. Where the cycle is not one of the drawable shapes the walk still closes it as before,
and `_contributions` reports why rather than leaving a reader to notice by eye.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ._emission_context import (
    EmissionContext,
    LaneCursor,
    Swimlanes,
    asked,
    emit_step_note,
    maybe_switch_lane,
)
from ._emission_steps import emit_action, emit_decision, emit_end, emit_object, emit_switch
from ._step_cycles import Loop
from ._step_links import puml_text, sentinel_wrapped, user_link_suffix

__all__ = ["EmissionContext", "LaneCursor", "Swimlanes", "emit_from", "emit_orphans", "emit_until_join"]


def is_join(step_id: str, ctx: EmissionContext) -> bool:
    """A join is a fork-typed step that opens no branches — the bar the branches converge on.

    The model spells a fork and a join the same way, in `diagram_entities.fork[]`; what tells them
    apart is that a fork has outgoing `step-fork-branch` connections and a join has only incoming
    `step-flow`. That is why the join used to vanish: with no branches it emitted nothing, and the
    walk carried straight on through the continuation — once per branch.
    """
    step = ctx.graph.step_by_id.get(step_id)
    if step is None:
        return False
    return str(step.get("type") or "") == "fork" and not ctx.graph.fork_branches.get(step_id)


def emit_from(
    start_id: str,
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str] = frozenset(),
    path: frozenset[str] = frozenset(),
) -> None:
    """Emit from *start_id* where no fork is waiting on a join, so one met here is owed to nobody.

    The four callers are the root walk, the pass over what it did not reach, and a fork's own
    continuation past its own join. Kept as its own name rather than folded into `emit_until_join`
    because discarding that return **silently** is the defect this release fixed: the name is where a
    reader learns the discard is the contract and not an oversight.
    """
    emit_until_join(start_id, ctx, lines, drawn, stops, path)


def emit_until_join(
    start_id: str,
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str] = frozenset(),
    path: frozenset[str] = frozenset(),
) -> str | None:
    """Emit from *start_id* onward, stopping at a join. Returns the join, or None if none was met.

    A branch of a fork ends where it reaches the join; the continuation beyond it belongs to the
    fork as a whole and is emitted once, by whoever opened it. *stops* carries the convergence
    points of every construct this walk is inside, so an arm ends where its enclosing decision or
    fork will draw the step it arrived at.

    *path* is the chain of steps this walk is inside. It, and not the set of everything drawn so far,
    is what ends the walk — so a step another branch already drew is drawn again here, and a step
    this walk is already inside is not. `drawn` only records what has been drawn at all, for the
    pass over whatever the walk never reached.

    The groupings this walk opens around its steps (`_groupings`) are closed where it ends, so a
    partition never outlives the arm that opened it.
    """
    base = len(ctx.groups.open)
    reached = _walk(start_id, ctx, lines, drawn, stops, path, base)
    ctx.groups.close_to(base, lines)
    return reached


def _walk(
    start_id: str,
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str],
    path: frozenset[str],
    base: int,
) -> str | None:
    graph = ctx.graph
    step_id: str | None = start_id
    # A join reached *by* this walk belongs to the fork that opened it, and is handed back. A join
    # this walk was sent to, because it is the convergence point of the construct just emitted, is
    # already that construct's own — so the walk carries on through it instead of handing it up.
    resumed_at_convergence = False
    surfaced_join: str | None = None
    walked = path
    while step_id and step_id not in stops and step_id not in walked:
        if is_join(step_id, ctx) and not resumed_at_convergence:
            return step_id
        ctx.groups.enter(step_id, base, lines)
        loop = ctx.loops.get(step_id)
        if loop is not None and step_id not in drawn:
            # The whole loop is emitted here, condition included, and the walk resumes past it. Only
            # when the header has not been drawn: a loop reached a second time from another branch is
            # an ordinary revisit, and re-opening `repeat` would draw the cycle twice.
            step_id = _emit_loop(loop, ctx, lines, drawn, stops, walked)
            walked = walked | frozenset(loop.body) | {loop.condition}
            resumed_at_convergence = False
            continue
        step = graph.step_by_id.get(step_id)
        if not step:
            break
        drawn.add(step_id)
        walked = walked | {step_id}
        # Asked of the graph as this walk goes on in it: not into a step it is inside, nor past a stop.
        convergence = graph.closed_at(stops | (walked - {step_id})).convergence_point(step_id)
        arm_stops = stops | ({convergence} if convergence else frozenset())
        surfaced = _emit_step(step, step_id, ctx, lines, drawn, arm_stops, walked)
        if surfaced is not None and surfaced_join is None:
            # A join reached inside the construct just emitted belongs to the fork that opened it,
            # which may be several levels out. Without this channel it was lost, and everything past
            # the join went undrawn. The walk carries on rather than returning here: one arm leaving
            # for the join says nothing about the other arm, whose own merge is still to be drawn.
            surfaced_join = surfaced
        resumed_at_convergence = convergence is not None
        step_id = convergence or graph.flow_next.get(step_id)
    return surfaced_join


def _emit_loop(
    loop: Loop,
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str],
    path: frozenset[str],
) -> str | None:
    """Emit *loop* as a `repeat`, and hand back where the flow continues.

    The body is walked by the ordinary emission with the condition as a stop, so a step inside a loop
    is drawn by the same code as a step outside one — including its lane switches, its note and any
    decision or fork nested within it.

    `backward:` carries the single step on the way round. One, because a second `backward:` line
    renders nothing at all on the pinned PlantUML — measured, with a clean render and no warning — so
    `_step_graph` refuses a longer return path rather than letting it be lost here.
    """
    graph = ctx.graph
    condition_step = graph.step_by_id.get(loop.condition) or {}
    # `repeat` draws the loop's entry point, so it belongs in the header's lane. The header's own
    # switch comes too late — it is part of the walk below — and the entry point was drawn in
    # whichever lane the walk was in before the loop. A drawn loop never crosses a lane
    # (`_step_cycles` refuses one that does), so the header's lane is the loop's. A header with no
    # lane is left to the walk, which reports it.
    if ctx.lanes.index.get(loop.header):
        maybe_switch_lane(loop.header, ctx, lines)
    lines.append("repeat")
    # Marked before the body is walked, because the walk asks `ctx.loops` at every step and would
    # otherwise re-open this same `repeat` on reaching the header again — endlessly. The mark does not
    # suppress the header's own emission: the walk decides that from the path it carries, not from
    # what has been drawn.
    drawn.add(loop.header)
    emit_until_join(loop.header, ctx, lines, drawn, stops | {loop.condition}, path)
    for step_id in loop.backward:
        step = graph.step_by_id.get(step_id)
        if step is None:
            continue
        drawn.add(step_id)
        label = puml_text(str(step.get("label") or "action"))
        lines.append(f"backward:{sentinel_wrapped(step, label)}{user_link_suffix(step)};")
        # Attached to the `backward:` step, either side, as to any action (measured).
        emit_step_note(step_id, ctx, lines)
    # Marked drawn *by* this line: the condition is the diamond at the foot of the loop, so nothing
    # else may draw it — and `emit_orphans` would otherwise find it unemitted and draw it again.
    drawn.add(loop.condition)
    question = asked(condition_step)
    then_label = puml_text(str(condition_step.get("then_label") or ""))
    else_label = puml_text(str(condition_step.get("else_label") or ""))
    going_round, leaving = (
        (then_label, else_label) if loop.looping_arm == "then" else (else_label, then_label)
    )
    lines.append(
        f"repeat while ({sentinel_wrapped(condition_step, question)}"
        f"{user_link_suffix(condition_step)}) is ({going_round}) not ({leaving})"
    )
    return loop.exit_target


def emit_orphans(
    branch_owned: set[str], ctx: EmissionContext, lines: list[str], drawn: set[str]
) -> None:
    """Draw whatever the walk from the root did not reach.

    Chain heads first, so a second disconnected chain is drawn from its start rather than from
    whichever of its steps happens to be declared first. Then anything still unemitted, which is
    what a step graph reachable only through a back edge comes down to: every step of a cycle is
    owned by a branch, so nothing in it is a head.
    """
    for step_id in ctx.graph.step_by_id:
        if step_id not in branch_owned and step_id not in drawn:
            emit_from(step_id, ctx, lines, drawn)
    for step_id in ctx.graph.step_by_id:
        if step_id not in drawn:
            emit_from(step_id, ctx, lines, drawn)


def _emit_step(
    step: dict[str, Any],
    step_id: str,
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str],
    path: frozenset[str],
) -> str | None:
    """Emit this step, and hand back a join reached inside it for an enclosing fork to close on."""

    def walk(first: str) -> str | None:
        return emit_until_join(first, ctx, lines, drawn, stops, path)

    match str(step.get("type") or ""):
        case "action":
            emit_action(step, step_id, ctx, lines)
        case "object_node":
            emit_object(step, step_id, ctx, lines)
        case "end":
            emit_end(step, step_id, ctx, lines)
        case "decision":
            return emit_decision(step, step_id, ctx, lines, walk, path, stops)
        case "switch":
            return emit_switch(step, step_id, ctx, lines, walk)
        case "fork":
            # No sentinel link here: PlantUML's `fork` keyword takes no label/link argument at
            # all (`fork [[url]]` is a syntax error) and renders as an unlabeled, ungrouped bar
            # with no distinguishing SVG attribute — forks are not selectable in the viewer.
            branches = ctx.graph.fork_branches.get(step_id) or ()
            if branches:
                # Only a fork switches lane. A join emits nothing at all, so a lane switch before one
                # would be a bar in a lane with no activity in it.
                maybe_switch_lane(step_id, ctx, lines)
                _emit_fork(step_id, branches, ctx, lines, drawn, stops, path)
    # A fork consumes its own join and must not hand it to an enclosing fork.
    return None


def _emit_fork(
    step_id: str,
    branches: Sequence[str],
    ctx: EmissionContext,
    lines: list[str],
    drawn: set[str],
    stops: frozenset[str],
    path: frozenset[str],
) -> None:
    lines.append("fork")
    emit_step_note(step_id, ctx, lines)
    # Each branch stops where it reaches the join or the step every branch converges on. Without
    # that stop every branch ran on to the end of the graph, so the whole continuation was repeated
    # once per branch and nested forks multiplied it.
    joins: list[str] = []
    for index, branch_start in enumerate(branches):
        if index > 0:
            lines.append("fork again")
        reached = emit_until_join(branch_start, ctx, lines, drawn, stops, path)
        if reached is not None:
            joins.append(reached)
    lines.append("end fork")
    # The continuation belongs to the fork, not to any branch, so it is emitted once here. A branch
    # that never reaches the join contributes nothing to this; the first join any branch did reach
    # is the one the fork closes on. Where the branches converge instead, the walk that opened this
    # fork continues at the convergence point and this is not reached.
    if joins:
        join_id = joins[0]
        drawn.add(join_id)
        after_join = ctx.graph.flow_next.get(join_id)
        if after_join:
            emit_from(after_join, ctx, lines, drawn, stops, path | {join_id})
