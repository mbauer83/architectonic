"""A candidate as one reader may see it, and a reader's edit laid back over what they may not.

A candidate names the model's content in five places: the entities it is read over (`scope`), what it
answers and satisfies, the diagram it is drawn on, and its operations, each of which names the entities
it changes and carries their fields as its base. A reader who may not see one of those is answered the
candidate without it, and told only **how many** such items there are (`WithinReach.outside`): never
which, never their ids, whose slugs carry names. This is the same judgement every scoped read makes
(`application.artifacts.scoped_store`), asked through a `Reach` the caller builds from that reader.

An edit by that reader is made over what they were answered, so it is **laid back over** the stored
candidate (`kept_outside_reach`): what they could not see is kept as it was, in its place. An edit that
**names** something outside their reach is refused (`refuse_what_is_not_read`) — and since a hidden id and
an id of nothing must not be told apart, the test is whether the reader finds it in the model, not whether
it is hidden: both are refused in the same words.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from src.application.change_sets.candidate_architecture import CandidateArchitecture, TargetState
from src.application.change_sets.change_set import ChangeSet
from src.application.change_sets.coherence import entities_mentioned
from src.application.change_sets.operations import Operation
from src.domain.artifact_id import canonical_entity_key, is_entity_id


class Reach(Protocol):
    """What one reader reaches of the model."""

    def sees(self, reference: str) -> bool:
        """False only where *reference* names stored content the reader may not see."""
        ...

    def finds(self, reference: str) -> bool:
        """True where the reader reads stored content by *reference*."""
        ...


class NotWithinReach(ValueError):
    """An edit names something its writer does not find in the model: hidden from them, or not stored."""


@dataclass(frozen=True, slots=True)
class WithinReach:
    """The candidate as its reader may see it, and how many of its items are outside their reach."""

    candidate: CandidateArchitecture
    outside: int


def within_reach(candidate: CandidateArchitecture, reach: Reach) -> WithinReach:
    """*candidate* without what *reach* does not see, and the count of what was left out."""
    scope, answers, satisfies = (
        _seen(refs, reach) for refs in (candidate.scope, candidate.answers, candidate.satisfies)
    )
    operations = tuple(op for op in candidate.changes.operations if _sees_operation(op, reach))
    diagram = candidate.diagram if candidate.diagram is None or reach.sees(candidate.diagram) else None
    target_state, target_outside = _target_within(candidate.target_state, reach)
    outside = (
        len(candidate.scope) - len(scope) + len(candidate.answers) - len(answers)
        + len(candidate.satisfies) - len(satisfies) + len(candidate.changes.operations) - len(operations)
        + (candidate.diagram != diagram) + target_outside
    )
    if not outside:
        return WithinReach(candidate, 0)
    seen = replace(
        candidate, scope=scope, answers=answers, satisfies=satisfies, diagram=diagram, target_state=target_state,
        changes=replace(candidate.changes, operations=operations),
    )
    return WithinReach(seen, outside)


def kept_outside_reach(
    stored: CandidateArchitecture, edited: CandidateArchitecture, reach: Reach,
) -> CandidateArchitecture:
    """*edited* — made over what its reader saw of *stored* — with what they could not see kept from *stored*.

    A list the reader left as they saw it is kept whole and in its order; one they changed is theirs, with
    the hidden items after it. A diagram outside their reach is not theirs to move, so naming another is
    refused rather than ignored.
    """
    if stored.diagram is not None and not reach.sees(stored.diagram) and edited.diagram is not None:
        raise NotWithinReach(
            f"{stored.id} is drawn on a diagram outside your reach, which you cannot change. Leave `diagram` out."
        )
    hidden_operations = tuple(op for op in stored.changes.operations if not _sees_operation(op, reach))
    return replace(
        edited,
        scope=_kept(stored.scope, edited.scope, reach),
        answers=_kept(stored.answers, edited.answers, reach),
        satisfies=_kept(stored.satisfies, edited.satisfies, reach),
        diagram=stored.diagram if stored.diagram is not None and not reach.sees(stored.diagram) else edited.diagram,
        target_state=stored.target_state if _target_within(stored.target_state, reach)[1] else edited.target_state,
        changes=ChangeSet(
            (*edited.changes.operations, *hidden_operations), edited.changes.repository_revision,
            edited.changes.format_version,
        ) if hidden_operations else edited.changes,
    )


def names_of(candidate: CandidateArchitecture) -> frozenset[str]:
    """Every reference *candidate* names in the model, by the key an entity is matched under."""
    return frozenset(canonical_entity_key(one) for one in (
        *candidate.scope, *candidate.answers, *candidate.satisfies,
        *((candidate.diagram,) if candidate.diagram else ()),
        *(one for op in candidate.changes.operations for one in entities_mentioned(op)),
    ))


def operations_naming(operations: Iterable[Operation]) -> tuple[str, ...]:
    """What *operations* name in the model."""
    return tuple(one for op in operations for one in entities_mentioned(op))


def refuse_what_is_not_read(named: Iterable[str], already: Collection[str], reach: Reach) -> None:
    """Refused where an artifact id in *named*, other than one *already* named, is not found by *reach*.

    *already* is what the reader was answered — an id it holds stays nameable after its entity is gone.
    """
    unread = sorted({
        one for one in named
        if is_entity_id(one) and canonical_entity_key(one) not in already and not reach.finds(one)
    })
    if unread:
        raise NotWithinReach(
            f"The candidate cannot name {', '.join(unread)}: it is not in the model as you may read it."
        )


def _seen(references: Sequence[str], reach: Reach) -> tuple[str, ...]:
    return tuple(one for one in references if reach.sees(one))


def _sees_operation(operation: Operation, reach: Reach) -> bool:
    return all(reach.sees(one) for one in entities_mentioned(operation))


def _kept(stored: tuple[str, ...], edited: tuple[str, ...], reach: Reach) -> tuple[str, ...]:
    hidden = tuple(one for one in stored if not reach.sees(one))
    if not hidden or edited == _seen(stored, reach):
        return stored if hidden else edited
    return (*edited, *hidden)


def _target_within(state: TargetState | None, reach: Reach) -> tuple[TargetState | None, int]:
    """*state* without the copies and additions *reach* does not see, and how many were left out; a target
    state whose plateaus or gap are hidden is left out whole, as one item."""
    if state is None:
        return None, 0
    if not all(reach.sees(one) for one in (state.baseline, state.target, state.gap)):
        return None, 1
    copies = {original: copy for original, copy in state.copies.items() if reach.sees(original) and reach.sees(copy)}
    added = {alias: artifact_id for alias, artifact_id in state.added.items() if reach.sees(artifact_id)}
    outside = len(state.copies) - len(copies) + len(state.added) - len(added)
    return (replace(state, copies=copies, added=added) if outside else state), outside
