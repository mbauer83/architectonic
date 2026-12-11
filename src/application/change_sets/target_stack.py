"""A candidate applied as a target state over candidates beneath it that are target states themselves.

A target state leaves the baseline as it is, so the model does not hold what the candidate beneath
changed where the upper candidate's operations name it: it holds a "(target)" copy of each element that
candidate changed, and a draft of each element it added. The upper candidate's target state is written
beside that one. Read through it (`standing_on`), an element the lower candidate changed is its copy,
and an element it added is the draft under the id chosen for it — so the upper candidate's own copy
traces to the lower one's copy, and its Baseline plateau holds what it replaces of the lower target.

**Recorded by the original** (`recorded_by_original`). A target state records each copy under the element
it stands for. Over a lower target state that is still the baseline's element, not the lower copy: when
the lower candidate moves into the baseline its copy goes and every relation drawn to it is carried to the
original, and the upper target state then reads as one written over the baseline, which its own move
expects.

**Pure.** Which candidates are beneath, and their records, are the caller's to read.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

from src.application.change_sets.candidate_architecture import CandidateArchitecture, TargetState
from src.application.change_sets.change_set import ChangeSet
from src.application.change_sets.created_names import chosen_ids, named_through, spoken
from src.domain.artifact_id import canonical_entity_key


def target_states_beneath(stack: Sequence[CandidateArchitecture]) -> tuple[CandidateArchitecture, ...]:
    """The candidates under the top of *stack* that stand in the model as target states, lowest first."""
    return tuple(layer for layer in stack[:-1] if layer.target_state is not None)


def copies_beneath(stack: Sequence[CandidateArchitecture]) -> Mapping[str, str]:
    """Where each element a target state beneath changed stands meanwhile: its copy, the uppermost one's."""
    return {
        original: copy
        for layer in target_states_beneath(stack) if layer.target_state is not None
        for original, copy in layer.target_state.copies.items()
    }


def written_beneath(stack: Sequence[CandidateArchitecture]) -> tuple[str, ...]:
    """Every element the target states beneath wrote that the top may name: their copies and what they added."""
    return tuple(
        element
        for layer in target_states_beneath(stack) if layer.target_state is not None
        for element in (*layer.target_state.copies.values(), *layer.target_state.added.values())
    )


def standing_on(stack: Sequence[CandidateArchitecture]) -> CandidateArchitecture:
    """The top of *stack* as it reads over the target states beneath it.

    Each element a target state beneath changed is named by its copy, and each it added by the id chosen
    for it, since those candidates' operations are in the model in that form and no longer laid over it.
    """
    top, copies = stack[-1], copies_beneath(stack)
    chosen = chosen_ids(layer.changes for layer in target_states_beneath(stack))

    def over_the_target(reference: str) -> str:
        return copies.get(canonical_entity_key(reference)) or spoken(reference, chosen)

    operations = tuple(named_through(operation, over_the_target) for operation in top.changes.operations)
    return replace(top, changes=ChangeSet(operations, top.changes.repository_revision))


def sets_laid_over(stack: Sequence[CandidateArchitecture]) -> tuple[ChangeSet, ...]:
    """The change sets beneath the top that are still read over the model: those of no target state."""
    return tuple(layer.changes for layer in stack[:-1] if layer.target_state is None)


def recorded_by_original(state: TargetState, stack: Sequence[CandidateArchitecture]) -> TargetState:
    """*state* with each copy recorded under the baseline's element, where it was planned over a copy beneath."""
    originals = {canonical_entity_key(copy): original for original, copy in copies_beneath(stack).items()}
    return replace(state, copies={
        originals.get(canonical_entity_key(stood_on), stood_on): copy for stood_on, copy in state.copies.items()
    })
