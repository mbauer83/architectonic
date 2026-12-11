"""The candidate architecture: a named candidate change to the architecture.

Content, where a change set is mechanism. A person or an agent writes one deliberately, as part of
the work, and who wrote it is not recorded on it: it has a name a reader can tell from its siblings,
a short description of its core idea, a rationale, the end states it answers and the requirements it
satisfies, and a place in the work — drafted, offered, integrated, rejected
or superseded. An adaptation in a stress analysis is one.

**It holds a change set; it is not one.** What it proposes is `changes`, the same operation value a
diagram edit session and a proposed change use. Everything that reads operations — standing,
composition, overlap, order — takes the change set, so none of it needs a name or a work state to
run, and nothing here is restated there.

**This lifecycle is the work's, not the mechanism's.** `rejected` is a considered alternative that
lost and is kept as one. A proposed change's coordination states (`proposed_change`) are a different
vocabulary about a different thing and are not touched.

**A candidate may be read on top of a parent**, which may have one of its own, to any depth: the naive
architecture started from an existing candidate, then adaptations of it, then a candidate built on
an adaptation. Which candidates a stack holds, and that it is not a circle, is `stacking`'s.

**Its scope is what it reads live.** `scope` names, by stable id, the model's entities the candidate is drawn over
without changing them: a naive architecture started from the current model within a scope copies
nothing, and the model's later changes show through. A candidate started empty has none.

**It may be drawn on a stored diagram.** `diagram` names the diagram its reader sees it on — the one its
scope was chosen from, or one that applies the viewpoint it was chosen by. A candidate stacked on another
is drawn on the nearest diagram its stack names (`drawn_on`); one that names none is drawn as a view
generated from its scope.

**What `answers` and `satisfies` hold is opaque here.** They are references whose form is decided by
whoever stores a candidate. The value only keeps them.

**Its description is not its rationale.** `description` states the idea in a sentence or two — what a reader
compares when choosing which adaptations to integrate — and is held to `DESCRIPTION_LIMIT` characters;
`rationale` is the longer argument for it, and is not limited.

**It may stand in the model as a target state** (`target_state`): applied beside the baseline rather than
onto it, until it is moved into the baseline (`target_state.py`, `target_move.py`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, TypeAlias, get_args

from src.application.change_sets.change_set import ChangeSet
from src.application.change_sets.coherence import dangling
from src.domain.artifact_id import canonical_entity_key

#: Where a candidate is in the work. `draft` is the only state in which its operations may change;
#: `candidate` offers it for integration; the other three are terminal.
CandidateState: TypeAlias = Literal["draft", "candidate", "integrated", "rejected", "superseded"]

#: The closed set, so a refusal lists the states rather than restating them as strings.
CANDIDATE_STATES: tuple[CandidateState, ...] = get_args(CandidateState)

#: The state a candidate is written in, and the only one whose operations an edit may change.
DRAFT: CandidateState = "draft"


#: Where a candidate may move by an edit, from each state. A draft is offered (`candidate`) and an offer
#: withdrawn (`draft`); either may be set aside as `rejected` or `superseded`. `integrated` is not here:
#: a candidate becomes integrated only by being applied, which writes what it says onto the model. The
#: three terminal states move nowhere.
EDITABLE_TRANSITIONS: dict[CandidateState, frozenset[CandidateState]] = {
    "draft": frozenset({"candidate", "rejected", "superseded"}),
    "candidate": frozenset({"draft", "rejected", "superseded"}),
    "integrated": frozenset(),
    "rejected": frozenset(),
    "superseded": frozenset(),
}

#: The states a candidate may be written in when it is new.
INITIAL_STATES: frozenset[CandidateState] = frozenset({"draft", "candidate"})


def refused_transition(was: CandidateState | None, becomes: CandidateState, *, applied: bool = False) -> str | None:
    """Why a candidate in state *was* (None: new) cannot be written in state *becomes*, or None when it can.

    *applied* is the apply's own write, the one way into `integrated`.
    """
    if was == becomes:
        return None
    if becomes == "integrated":
        return None if applied and was in INITIAL_STATES else (
            "A candidate becomes integrated only by being applied, which writes its operations onto the "
            "model: use apply (POST /api/candidates/<id>/apply, MCP candidate_apply)."
        )
    if was is None:
        return None if becomes in INITIAL_STATES else f"A new candidate starts as draft or candidate, not {becomes}."
    if becomes not in EDITABLE_TRANSITIONS[was]:
        allowed = sorted(EDITABLE_TRANSITIONS[was])
        then = f"it may become {', '.join(allowed)}" if allowed else "it is terminal and does not change"
        return f"A candidate in state {was} cannot become {becomes}: {then}."
    return None


def refused_while_targeted(
    was: CandidateArchitecture | None, becomes: CandidateArchitecture, *, applied: bool = False,
) -> str | None:
    """Why *was* cannot be written as *becomes* given its target state, or None when it can.

    A target state is recorded only by applying the candidate as one and cleared only by moving it into
    the baseline — both *applied* writes. While it is in the model the "(target)" copies say what the
    operations said, so the operations keep their claims and values (a re-base moves only their bases)
    and the state stays where the application put it.
    """
    before = was.target_state if was else None
    if becomes.target_state != before and not applied:
        return (
            "A target state is recorded by applying the candidate as one (candidate_apply_as_target_state) and "
            "cleared by moving it into the baseline (candidate_move_into_baseline)."
        )
    if was is None or before is None or applied:
        return None
    if becomes.state != was.state:
        return (
            f"{was.id} is in the model as a target state, so its state stays {was.state} until it is moved into "
            "the baseline."
        )
    # A re-base drops nothing here: it re-writes only drifted operations, whose value the model does not hold.
    if _claims_and_values(becomes.changes) != _claims_and_values(was.changes):
        return (
            f"{was.id} is in the model as a target state, which says what its operations say. They change only "
            "by a re-base, which moves their bases."
        )
    return None


def _claims_and_values(changes: ChangeSet) -> set[str]:
    """Each operation as what it claims and what it asks for, without what it was written against."""
    return {
        repr((operation.claim, getattr(operation, "value", None), getattr(operation, "fields", None)))
        for operation in changes.operations
    }


class MalformedCandidateArchitecture(ValueError):
    """A candidate architecture that cannot exist as stated. The message says why."""


@dataclass(frozen=True, slots=True)
class TargetState:
    """Where a candidate applied as a target state stands in the model, by the ids the application wrote.

    A Baseline and a Target plateau with a «gap» assessment between them; a "(target)" copy of each
    element the candidate changes, by the original's stable id; and the elements it adds, by the alias
    its operations name them with. Moving the target into the baseline reads these and takes the
    copies, the plateaus and the gap away again.
    """

    baseline: str
    target: str
    gap: str
    copies: Mapping[str, str] = field(default_factory=dict)
    added: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        named = (self.baseline, self.target, self.gap, *self.copies, *self.copies.values(), *self.added.values())
        if not all(named) or not all(self.added):
            raise MalformedCandidateArchitecture("a target state names every element it wrote by its id")
        object.__setattr__(self, "copies", {canonical_entity_key(o): c for o, c in self.copies.items()})

    @property
    def written(self) -> tuple[str, ...]:
        """What the target state wrote that a move into the baseline takes away again."""
        return (self.baseline, self.target, self.gap, *self.copies.values())


#: The longest a candidate's description may be: a sentence or two.
DESCRIPTION_LIMIT = 300


@dataclass(frozen=True, slots=True)
class CandidateArchitecture:
    """A header, and the change set it proposes. Refuses to exist malformed."""

    id: str
    name: str
    rationale: str
    state: CandidateState
    changes: ChangeSet
    parent_id: str | None = None
    #: What the candidate answers and what it satisfies, as references whose form the store decides.
    answers: tuple[str, ...] = ()
    satisfies: tuple[str, ...] = ()
    #: The model's entities the candidate is read over without changing them, by id.
    scope: tuple[str, ...] = ()
    #: The stored diagram the candidate is drawn on, by id; None where it is drawn on what it stacks on.
    diagram: str | None = None
    #: Where its target state stands in the model, while it is there; None when it was not applied as one.
    target_state: TargetState | None = None
    #: Its core idea in a sentence or two, at most `DESCRIPTION_LIMIT` characters; empty where none is given.
    description: str = ""
    #: The candidates it was integrated from, by id, where it is an integration; empty where it is not.
    integrates: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # The model's entities by their stable id, as operations name them (`operations`).
        object.__setattr__(self, "scope", tuple(canonical_entity_key(ref) for ref in self.scope))
        refusal = _refusal(self)
        if refusal is not None:
            raise MalformedCandidateArchitecture(refusal)


def _refusal(candidate: CandidateArchitecture) -> str | None:
    if not candidate.id:
        return "a candidate architecture has an id"
    if not candidate.name:
        return (
            f"candidate architecture '{candidate.id}' has no name. It is named so a reader can tell "
            "it from its siblings."
        )
    if candidate.state not in CANDIDATE_STATES:
        return (
            f"{candidate.state!r} is not a state a candidate architecture can be in. "
            f"The states are {', '.join(CANDIDATE_STATES)}."
        )
    if len(candidate.description) > DESCRIPTION_LIMIT:
        return (
            f"candidate architecture '{candidate.id}' has a description of {len(candidate.description)} "
            f"characters. It states the core idea in a sentence or two, at most {DESCRIPTION_LIMIT}; the "
            "argument for it belongs in the rationale."
        )
    if candidate.diagram == "":
        return f"candidate architecture '{candidate.id}' names an empty diagram; omit it to be drawn on none"
    if candidate.parent_id == candidate.id:
        return f"candidate architecture '{candidate.id}' names itself as its parent"
    for label, references in (
        ("answers", candidate.answers), ("satisfies", candidate.satisfies), ("reads over", candidate.scope),
        ("integrates", candidate.integrates),
    ):
        if any(not reference for reference in references):
            return f"candidate architecture '{candidate.id}' has an empty reference among what it {label}"
        if len(set(references)) != len(references):
            return f"candidate architecture '{candidate.id}' names the same thing twice among what it {label}"
    if candidate.parent_id is None:
        unresolved = dangling(candidate.changes.operations, frozenset())
        if unresolved:
            return (
                f"candidate architecture '{candidate.id}' names {', '.join(unresolved)}, which "
                "nothing in it creates, and it has no parent that could. Add the create, or name "
                "the entity by its id."
            )
    return None
