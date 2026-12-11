"""Applying a candidate architecture directly: what would be written, or the sentence that refuses it.

A candidate has one representation, its change set, and one way into the model, the write path.
Applying it writes its own operations onto the model as it stands now. Whether that is allowed is
decided here from facts already computed elsewhere — the candidate's state, the stack beneath it, and
each operation's standing — so nothing about operations is judged a second time:

* a terminal candidate is a record of what happened, and is not applied again;
* a candidate read on top of another is written over what the model holds of that one. Onto the
  baseline that is the other integrated, or its operations would name what the baseline does not hold.
  As a target state it may also be the other's own target state (`in_the_model`), beside which this
  one is then written (`target_stack`);
* a `conflicting` operation has nothing to apply to, and its own reason is the refusal;
* a `drifted` operation would overwrite what someone wrote since, and the candidate is re-based
  first — that is the operation that writes it again against the model as it stands now;
* an `already-there` operation is skipped: the model already says it.

**Pure.** The write itself is the transport's, in one staged transaction; this decides what goes in.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from src.application.change_sets.candidate_architecture import CandidateArchitecture, CandidateState
from src.application.change_sets.candidate_reads import CandidateLookup, live_reading
from src.application.change_sets.change_set import ChangeSet
from src.application.change_sets.operations import CreateEntity
from src.application.change_sets.stacking import sets_beneath, stack_of
from src.application.change_sets.standing import OperationStanding, standing_of
from src.application.verification.artifact_verifier_registry import ArtifactRegistry

#: Where a candidate is once its operations are in the model.
INTEGRATED: CandidateState = "integrated"

#: The states a candidate stays in for good. Applying one would repeat or contradict what happened.
TERMINAL: frozenset[CandidateState] = frozenset({"integrated", "rejected", "superseded"})


@dataclass(frozen=True, slots=True)
class Application:
    """What applying a candidate would write, and why it would not, if it would not."""

    candidate: CandidateArchitecture
    standing: tuple[OperationStanding, ...]
    #: The operations to write: everything that applies, nothing already there.
    applying: ChangeSet
    #: The creates the model already holds that `applying` may still name by alias — the stack's
    #: beneath it, and the candidate's own that were already there.
    named: ChangeSet
    #: The id each alias in the stack was given in advance, so a reference can be written as an id.
    ids: Mapping[str, str]
    refusal: str | None = None

    @property
    def integrated(self) -> CandidateArchitecture:
        """The candidate as it stands once its operations are in the model."""
        return replace(self.candidate, state=INTEGRATED)


#: Whether a candidate beneath the one applied is in the model in the form the application is written over.
StandsBeneath = Callable[[CandidateArchitecture], bool]


def integrated(layer: CandidateArchitecture) -> bool:
    """What an application onto the baseline needs of each candidate beneath: its operations in the baseline."""
    return layer.state == INTEGRATED


def in_the_model(layer: CandidateArchitecture) -> bool:
    """What an application as a target state needs of each candidate beneath: integrated, or a target state."""
    return integrated(layer) or layer.target_state is not None


def application_of(
    candidate: CandidateArchitecture, store: CandidateLookup, registry: ArtifactRegistry,
    *, stands_on: StandsBeneath = integrated,
) -> Application:
    """Applying *candidate* to the model as it stands now, judged against the live records."""
    stack = stack_of(candidate, store.find)
    standing = standing_of(candidate.changes, live_reading(stack, registry), beneath=sets_beneath(stack))
    return judged(candidate, stack, standing, stands_on=stands_on)


def judged(
    candidate: CandidateArchitecture,
    stack: Sequence[CandidateArchitecture],
    standing: Sequence[OperationStanding],
    *,
    stands_on: StandsBeneath = integrated,
) -> Application:
    """The application, refused in a sentence where the state, the stack or a standing forbids it."""
    revision = candidate.changes.repository_revision
    applying = tuple(item.operation for item in standing if item.standing != "already-there")
    present = tuple(
        item.operation for item in standing
        if item.standing == "already-there" and isinstance(item.operation, CreateEntity)
    )
    lower = tuple(create for layer in stack[:-1] for create in layer.changes.created.values())
    ids = {
        create.ref: create.artifact_id
        for layer in stack for create in layer.changes.created.values() if create.artifact_id
    }
    return Application(
        candidate=candidate,
        standing=tuple(standing),
        applying=ChangeSet(applying, revision),
        named=ChangeSet((*lower, *present), revision),
        ids=ids,
        refusal=_refusal(candidate, stack, standing, stands_on),
    )


def _refusal(
    candidate: CandidateArchitecture,
    stack: Sequence[CandidateArchitecture],
    standing: Sequence[OperationStanding],
    stands_on: StandsBeneath,
) -> str | None:
    if candidate.state in TERMINAL:
        return f"{candidate.id} is {candidate.state}, so it is not applied again. Start a new candidate."
    if candidate.target_state is not None:
        return (
            f"{candidate.id} is in the model as a target state, so it is applied by moving that into the "
            "baseline (candidate_move_into_baseline)."
        )
    pending = [layer for layer in stack[:-1] if not stands_on(layer)]
    if pending:
        return _not_beneath(candidate, pending)
    if not candidate.changes.operations:
        return f"{candidate.id} has no operations, so there is nothing to apply."
    conflicting = [item.reason for item in standing if item.standing == "conflicting"]
    if conflicting:
        return f"{candidate.id} cannot be applied: {' '.join(conflicting)}"
    drifted = [item.reason for item in standing if item.standing == "drifted"]
    if drifted:
        return (
            f"{candidate.id} cannot be applied until it is re-based: the model changed under "
            f"{_count(len(drifted))} since {'it was' if len(drifted) == 1 else 'they were'} written. "
            f"{' '.join(drifted)}"
        )
    return None


def _not_beneath(candidate: CandidateArchitecture, pending: Sequence[CandidateArchitecture]) -> str:
    """Why *candidate* cannot be written over *pending*, the candidates beneath it, and what would let it be."""
    named, one = ", ".join(layer.id for layer in pending), len(pending) == 1
    if all(layer.target_state is not None for layer in pending):
        return (
            f"{candidate.id} is read on top of {named}, which {'stands' if one else 'stand'} in the model as "
            f"{'a target state' if one else 'target states'} and {'is' if one else 'are'} not integrated. Apply "
            f"{candidate.id} as a target state beside {'it' if one else 'them'} "
            f"(candidate_apply_as_target_state), or move {'it' if one else 'them'} into the baseline first "
            "(candidate_move_into_baseline)."
        )
    return (
        f"{candidate.id} is read on top of {named}, which {'is' if one else 'are'} not integrated. Apply "
        f"{'it' if one else 'them'} first."
    )


def _count(drifted: int) -> str:
    return "one of its operations" if drifted == 1 else f"{drifted} of its operations"
