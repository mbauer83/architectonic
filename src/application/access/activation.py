"""The active policy set: what a system administrator verified and activated, and what holds until they do again.

A deployment decides by the shipped policies and by a set of its own that system administrators write. That set
takes effect only through **activation**, which refuses a set that

* does not parse or validate against the schema,
* would deny a system administrator an administration operation — the administrator floor already ignores such a policy,
  so accepting it would store a rule that reads as in force and is not,
* has a policy whose evaluation fails on any cell of the grid: Cedar skips an erroring policy, a `forbid`
  included, so every cell it errors on would silently answer without it.

**A change no person made cannot widen.** Activation records what the set answers over the grid for a set
of subjects, with the facts those answers were computed from. The answers depend on three things: the
policies, the schema and the engine. When the schema or the engine changes under the same policies — an
upgrade — the same subjects are asked again with the same facts. A cell that answers less applies at once.
A cell that answers more is denied to everyone until a system administrator activates again, and system
administrators are told.

With no usable set at all — the stored policies no longer validate — nothing is permitted except what the
administrator floor gives system administrators, which is what they need to activate one.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from src.application.access.activation_history import ActivationEntry
from src.application.access.authorization import AccessRequest, Authorizer, PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import Grant
from src.application.access.principal_facts import facts_at
from src.application.access.scope_mask import MASK_ACTIONS, Cell, GridAuthorizer, MaskAction, cell_key, cell_of
from src.application.identity.ports import IdentityView
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import SYSTEM, PrincipalId
from src.domain.operation_resource import Deployment, RepositoryResource, ResourceReference

AWAITING_REACTIVATION: Final = "awaiting-reactivation"
NO_POLICY_SET: Final = "no-policy-set"

Pair = tuple[Cell, MaskAction]


class PolicySetInvalid(ValueError):
    """The policy set is refused; `problems` says why, one sentence each, naming the policy where one is at fault."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("; ".join(problems))


@dataclass(frozen=True, slots=True)
class Activation:
    """What a set of answers is an answer of: the policies, the schema and the engine that evaluated them."""

    policy_digest: str
    schema_digest: str
    engine_version: str

    @property
    def id(self) -> str:
        return hashlib.sha256(
            "\x00".join((self.policy_digest, self.schema_digest, self.engine_version)).encode()
        ).hexdigest()[:24]


class PolicyEngine(Authorizer, GridAuthorizer, Protocol):
    """A policy adapter over one policy text: it decides a request and a principal's grid, and says what
    its answers are answers of."""

    @property
    def activation(self) -> Activation: ...

    @property
    def roles(self) -> tuple[str, ...]:
        """The roles an assignment may name under this policy text."""
        ...


@dataclass(frozen=True, slots=True)
class Subject:
    """Someone the grid is evaluated for, with the facts the evaluation used — kept, so the same question
    can be asked again later."""

    label: str
    principal_id: PrincipalId
    system_administrator: bool = False
    groups: frozenset[str] = frozenset()
    grants: tuple[Grant, ...] = ()

    @property
    def facts(self) -> PrincipalFacts:
        return PrincipalFacts(self.system_administrator, self.groups, self.grants)


@dataclass(frozen=True, slots=True)
class ActivationRecord:
    policies: str
    activation: Activation
    by: str
    at: int
    cells: tuple[Cell, ...]
    #: What each subject was permitted when the set was activated.
    snapshot: tuple[tuple[Subject, frozenset[Pair]], ...]
    #: Cells that a later change of schema or engine widened; denied until the set is activated again.
    awaiting: frozenset[Pair] = frozenset()
    #: The activation id the snapshot was last compared under.
    evaluated_as: str = ""


class PolicyActivations(Protocol):
    """Where activations are kept, newest last. Nothing is removed: the history is the record of who
    changed what the deployment permits."""

    def latest(self) -> ActivationRecord | None: ...
    def history(self) -> tuple[ActivationEntry, ...]: ...
    def policies_at(self, sequence: int) -> str | None: ...
    def record(self, record: ActivationRecord) -> None: ...
    def amend_latest(self, *, awaiting: frozenset[Pair], evaluated_as: str) -> None: ...


_ADMINISTRATOR = PrincipalId("reference:system-administrator")


def reference_subjects(engagement: str | None) -> tuple[Subject, ...]:
    """Subjects every deployment has in kind, whoever its accounts are: a system administrator, an account with no role,
    and a holder of each role on the engagement."""
    subjects = [
        Subject("a system administrator", _ADMINISTRATOR, system_administrator=True),
        Subject("an account with no role", _nobody()),
    ]
    if engagement:
        subjects += [
            Subject(
                f"a {role} of the engagement", PrincipalId(f"reference:{role}"),
                grants=(Grant("account", f"reference:{role}", role, GrantScope(engagement)),),
            )
            for role in (READER, WRITER, ADMIN)
        ]
    return tuple(subjects)


def _nobody() -> PrincipalId:
    return PrincipalId("reference:nobody")


def account_subjects(view: IdentityView, now: int) -> tuple[Subject, ...]:
    """Every account that can be used now, with the facts the store holds about it."""
    subjects = []
    for account in view.accounts():
        if not account.usable_at(now):
            continue
        facts = facts_at(view, account.id, now)
        administers = facts.system_administrator
        subjects.append(Subject(f"account {account.id}", account.id, administers, facts.groups, facts.grants))
    return tuple(subjects)


def permitted_over(
    engine: PolicyEngine, subjects: Iterable[Subject], cells: Sequence[Cell],
) -> tuple[tuple[tuple[Subject, frozenset[Pair]], ...], tuple[str, ...]]:
    """What each subject is permitted over `cells`, and every policy whose evaluation failed somewhere."""
    snapshot, errors = [], set()
    for subject in subjects:
        answers = engine.answer_cells(subject.principal_id, subject.facts, cells)
        errors.update(error for answer in answers.values() for error in answer.errors)
        snapshot.append((subject, frozenset(
            pair for pair, answer in answers.items() if answer.permitted and not answer.errors
        )))
    return tuple(snapshot), tuple(sorted(errors))


def _administrator_floor_problems(engine: PolicyEngine, engagement: str | None) -> list[str]:
    """Administration operations the set would deny a system administrator."""
    from src.application.operations import CATALOG  # noqa: PLC0415

    administrator = PrincipalFacts(system_administrator=True)
    places: tuple[ResourceReference, ...] = (Deployment(), RepositoryResource("engagement"))
    problems = []
    for operation in sorted(CATALOG.by_id.values(), key=lambda operation: operation.operation_id):
        if operation.action != "administer":
            continue
        for place in places:
            asked = AccessRequest(
                _ADMINISTRATOR, administrator, "administer", operation.operation_id, lambda place=place: place,
                engagement,
            )
            answer = engine.answer(asked)
            if answer.errors or not answer.permitted:
                blamed = ", ".join(answer.errors or answer.determining) or "no policy permits it"
                problems.append(
                    f"It would deny a system administrator `{operation.operation_id}` ({blamed}). "
                    "System administrators always "
                    "reach the administration operations."
                )
                break
    return problems


@dataclass(frozen=True, slots=True)
class MaskChange:
    """One subject gaining or losing one action on one cell."""

    subject: str
    cell: Cell
    action: MaskAction


@dataclass(frozen=True, slots=True)
class PolicyPreview:
    """What activating a policy set would change, for the system administrator who decides whether to."""

    problems: tuple[str, ...]
    gained: tuple[MaskChange, ...]
    lost: tuple[MaskChange, ...]
    #: Names exactly this change: the policies and every gain and loss. Activation can be held to it, and
    #: the decision log records it.
    digest: str


class NoPolicySet:
    """Permits nothing. What decides when the stored set cannot be used; the administrator floor is outside it."""

    activation = Activation(NO_POLICY_SET, "", "")
    activation_id = activation.id
    roles: tuple[str, ...] = ()

    def answer(self, request: AccessRequest) -> PolicyAnswer:
        return PolicyAnswer(False, (NO_POLICY_SET,))

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[Pair, PolicyAnswer]:
        return {(cell, action): PolicyAnswer(False, (NO_POLICY_SET,)) for cell in cells for action in MASK_ACTIONS}


class ActivePolicySet:
    """The policy set in force, replaced only by `activate`. It is the runtime's authorizer."""

    def __init__(
        self,
        build: Callable[[str], PolicyEngine],
        *,
        policies: str = "",
        activations: PolicyActivations | None = None,
    ) -> None:
        self._build = build
        self._activations = activations
        self._lock = threading.Lock()
        self._policies = policies
        self._engine: PolicyEngine = build(policies)
        self._awaiting: frozenset[Pair] = frozenset()
        self._record: ActivationRecord | None = None

    # -- deciding ---------------------------------------------------------------------------------

    @property
    def policies(self) -> str:
        return self._policies

    @property
    def awaiting(self) -> frozenset[Pair]:
        return self._awaiting

    @property
    def record(self) -> ActivationRecord | None:
        """Who put this set in force and when; None for a set nobody activated (no store of activations)."""
        return self._record

    def history(self) -> tuple[ActivationEntry, ...]:
        """Every activation there has been, oldest first; none where activations are not kept."""
        return self._activations.history() if self._activations is not None else ()

    def policies_at(self, sequence: int) -> str | None:
        """The policy text one activation put in force; None where there is no such activation."""
        return self._activations.policies_at(sequence) if self._activations is not None else None

    @property
    def activation(self) -> Activation:
        return self._engine.activation

    @property
    def roles(self) -> tuple[str, ...]:
        return self._engine.roles

    @property
    def activation_id(self) -> str:
        """The engine's activation and the cells held back: both change what is answered."""
        held = json.dumps(sorted((*cell_key(cell), action) for cell, action in self._awaiting))
        return hashlib.sha256(f"{self._engine.activation.id}\x00{held}".encode()).hexdigest()[:24]

    def answer(self, request: AccessRequest) -> PolicyAnswer:
        engine, awaiting = self._engine, self._awaiting
        if awaiting and request.action != "administer":
            try:
                cell = cell_of(request.resource(), request.engagement)
            except ValueError:
                cell = None
            if cell is not None and (cell, request.action) in awaiting:
                return PolicyAnswer(False, (AWAITING_REACTIVATION,))
        return engine.answer(request)

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[Pair, PolicyAnswer]:
        engine, awaiting = self._engine, self._awaiting
        answers = dict(engine.answer_cells(principal_id, facts, cells))
        for pair in awaiting & answers.keys():
            answers[pair] = PolicyAnswer(False, (AWAITING_REACTIVATION,))
        return answers

    # -- changing ---------------------------------------------------------------------------------

    def problems_of(
        self, policies: str, *, subjects: Sequence[Subject], cells: Sequence[Cell], engagement: str | None,
    ) -> tuple[str, ...]:
        """Why `policies` may not be activated; empty where it may."""
        try:
            engine = self._build(policies)
        except PolicySetInvalid as invalid:
            return invalid.problems
        return self._problems(engine, subjects, cells, engagement)

    def _problems(
        self, engine: PolicyEngine, subjects: Sequence[Subject], cells: Sequence[Cell], engagement: str | None,
    ) -> tuple[str, ...]:
        _, errors = permitted_over(engine, subjects, cells)
        failing = [
            f"A policy fails to evaluate, and a policy that fails is skipped, a forbid included: {error}"
            for error in errors
        ]
        return (*_administrator_floor_problems(engine, engagement), *failing)

    def preview(
        self, policies: str, *, subjects: Sequence[Subject], cells: Sequence[Cell], engagement: str | None,
    ) -> PolicyPreview:
        """What putting `policies` in force would change against what is in force now, subject by subject.

        Compared with what is answered now, held-back cells included, so a cell that activation would
        release shows as gained."""
        try:
            engine = self._build(policies)
        except PolicySetInvalid as invalid:
            return PolicyPreview(invalid.problems, (), (), preview_digest(policies, (), ()))
        after, _ = permitted_over(engine, subjects, cells)
        before, _ = permitted_over(self, subjects, cells)
        gained = tuple(
            MaskChange(subject.label, cell, action)
            for (subject, now_permitted), (_, was_permitted) in zip(after, before, strict=True)
            for cell, action in sorted(now_permitted - was_permitted, key=pair_key)
        )
        lost = tuple(
            MaskChange(subject.label, cell, action)
            for (subject, now_permitted), (_, was_permitted) in zip(after, before, strict=True)
            for cell, action in sorted(was_permitted - now_permitted, key=pair_key)
        )
        return PolicyPreview(
            self._problems(engine, subjects, cells, engagement), gained, lost, preview_digest(policies, gained, lost),
        )

    def activate(
        self, policies: str, *, by: str, now: int, subjects: Sequence[Subject], cells: Sequence[Cell],
        engagement: str | None,
    ) -> ActivationRecord:
        """Put `policies` in force, or raise `PolicySetInvalid` and leave the set in force as it was."""
        engine = self._build(policies)
        if problems := self._problems(engine, subjects, cells, engagement):
            raise PolicySetInvalid(problems)
        snapshot, _ = permitted_over(engine, subjects, cells)
        record = ActivationRecord(
            policies=policies, activation=engine.activation, by=by, at=now, cells=tuple(cells), snapshot=snapshot,
            evaluated_as=engine.activation.id,
        )
        with self._lock:
            if self._activations is not None:
                self._activations.record(record)
            self._policies, self._engine, self._awaiting, self._record = policies, engine, frozenset(), record
        return record

    def resume(
        self, *, now: int, subjects: Sequence[Subject], cells: Sequence[Cell], engagement: str | None,
    ) -> str | None:
        """Take up the set that was last activated, at start-up. Returns what system administrators must be told,
        if anything: that cells are held back, or that the stored set can no longer be used."""
        if self._activations is None:
            return None
        record = self._activations.latest()
        if record is None:
            # A deployment that never activated a set of its own runs the shipped one; recording it gives
            # the next upgrade something to compare against.
            self.activate(
                self._policies, by=str(SYSTEM.id), now=now, subjects=subjects, cells=cells, engagement=engagement,
            )
            return None
        try:
            engine = self._build(record.policies)
        except PolicySetInvalid as invalid:
            with self._lock:
                self._policies, self._engine, self._awaiting = record.policies, NoPolicySet(), frozenset()
                self._record = record
            return (
                "The active policy set is no longer valid under this version, so nothing is permitted except "
                f"administration by system administrators. Correct and activate it again: {invalid}"
            )
        awaiting, told = record.awaiting, None
        if engine.activation.id != record.evaluated_as:
            now_permitted, _ = permitted_over(engine, [subject for subject, _ in record.snapshot], record.cells)
            widened = frozenset(
                pair
                for (_, before), (_, after) in zip(record.snapshot, now_permitted, strict=True)
                for pair in after - before
            )
            awaiting = record.awaiting | widened
            self._activations.amend_latest(awaiting=awaiting, evaluated_as=engine.activation.id)
            if widened:
                told = (
                    "After an upgrade the active policy set permits more than when it was activated, in "
                    f"{len({cell for cell, _ in widened})} place(s). Those stay denied until a system administrator "
                    "activates the policy set again."
                )
        with self._lock:
            self._policies, self._engine, self._awaiting, self._record = record.policies, engine, awaiting, record
        return told


def pair_key(pair: Pair) -> tuple[str, str, str, str, str]:
    return (*cell_key(pair[0]), pair[1])


def preview_digest(policies: str, gained: Sequence[MaskChange], lost: Sequence[MaskChange]) -> str:
    def listed(changes: Sequence[MaskChange]) -> list[list[str]]:
        return [[change.subject, *cell_key(change.cell), change.action] for change in changes]

    stated = json.dumps([policies, listed(gained), listed(lost)])
    return hashlib.sha256(stated.encode()).hexdigest()[:24]
