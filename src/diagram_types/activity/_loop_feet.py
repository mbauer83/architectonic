"""Which decision of a cycle is the foot of the loop a `repeat` draws: the one that chooses whether to go
round again.

Beside `_step_cycles`, which asks it once per cycle and refuses the cycle where the answer is not one
decision. Apart from it because the answer has a rule of its own — a decision in the body that only leaves
to an end is not a foot — and that module was past the size one concern is read in.
"""

from __future__ import annotations

from ._step_graph import StepGraph


def single_successor_chain(graph: StepGraph, start: str, stop_at: frozenset[str]) -> tuple[str, ...]:
    """*start* and each step reachable from it by exactly one successor, until a branch or a stop.

    A chain, not a traversal: the moment a step offers two ways on, the chain ends and the caller
    decides what that branching means. Guarded against a cycle by `stop_at` plus its own visited set,
    since the graphs this reads are the cyclic ones.
    """
    chain: list[str] = []
    seen: set[str] = set()
    step_id: str | None = start
    while step_id and step_id not in seen and step_id not in stop_at:
        chain.append(step_id)
        seen.add(step_id)
        successors = graph.successors_of(step_id)
        step_id = successors[0] if len(successors) == 1 else None
    return tuple(chain)


def _conditions_in(graph: StepGraph, group: frozenset[str]) -> tuple[str, ...]:
    """The decisions of *group* with exactly one arm inside it — the candidates for the loop's foot.

    **Not "the step with a successor outside the group".** That reading counted a decision in the
    *body* as a second exit, because its arms end in steps that never return and so are not part of
    the cycle. It is what refused every loop holding a decision. What distinguishes the foot of a loop
    is that one arm goes round again and the other does not: exactly one arm inside the cycle.
    """
    return tuple(
        step_id for step_id in sorted(group)
        if graph.kind_of(step_id) == "decision"
        and sum(
            1 for arm in (graph.then_target.get(step_id), graph.else_target.get(step_id))
            if arm in group
        ) == 1
    )


def _leaves_to_an_end(graph: StepGraph, group: frozenset[str], decision: str) -> bool:
    """Does the arm of *decision* that leaves *group* end on every path?

    Such a decision is drawn in the loop's body as any other: an `if` one of whose arms stops there,
    inside the `repeat`, while the other carries on round. It chooses whether to leave, and it is not
    the loop's foot — nothing past the loop is reached through it. Counted as a second foot, it refused
    the ordinary retry: try, stop where it worked, else ask whether to try again.
    """
    leaving = next(
        (arm for arm in (graph.then_target.get(decision), graph.else_target.get(decision)) if arm not in group),
        None,
    )
    return graph.ends_on_every_path(leaving)


def feet_of(graph: StepGraph, group: frozenset[str], header: str) -> tuple[str, ...]:
    """The decisions that could each be the foot of the loop over *group*: one arm going round again,
    the other leaving.

    Where several qualify, the one whose way round runs straight back to *header* is the foot, provided
    every other only leaves to an end (`_leaves_to_an_end`). Otherwise all of them are answered, and
    the caller refuses the loop naming each.
    """
    candidates = _conditions_in(graph, group)
    if len(candidates) < 2:
        return candidates
    closing = tuple(
        decision for decision in candidates
        if _runs_straight_back(graph, group, decision, header)
    )
    others_end = all(_leaves_to_an_end(graph, group, other) for other in candidates if other not in closing)
    return closing if len(closing) == 1 and others_end else candidates


def _runs_straight_back(graph: StepGraph, group: frozenset[str], decision: str, header: str) -> bool:
    """Does the arm of *decision* that stays in *group* reach *header* with no branch on the way?"""
    staying = next(
        arm for arm in (graph.then_target.get(decision), graph.else_target.get(decision)) if arm in group
    )
    chain = single_successor_chain(graph, staying, stop_at=frozenset({header}))
    return staying == header or (bool(chain) and graph.successors_of(chain[-1]) == (header,))
