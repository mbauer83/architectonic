"""The scope mask: what one principal may read and write, cell by cell, computed once and reused.

Listing, filtering, hiding a control and offering a tool all ask the same question many times over a
finite space: repository x space x kind (x type). The mask is the policy's answer over that whole grid for
one principal with one credential, so those callers look a cell up and never hold a second opinion.

A cell answers an **action group** — read or write — on a collection. A policy about one named operation
changes that operation's own decision, which every request still gets at the enforcement point; it does
not move a cell.

**What a mask is valid for** is its key: the engagement, the principal, the credential's ceiling (a
session, or the digest of a token's scope), the activation of the policy set, and the identity store's
epoch and generation. The epoch is random per store instance and new after a restore, so a key never
names two states. A mask is stored under the key of the snapshot it was computed from — not the one the
request read before computing — so a computation that a revocation overtakes answers nothing afterwards.

**How long**: until the first expiry among the facts it used. An assignment that ends with no write to
announce it ends the mask with it.

**An evaluation error denies.** A cell whose evaluation reported an erroring policy is in neither set,
and the mask names the policies.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from src.application.access import policy_model as m
from src.application.access.authorization import PolicyAnswer, PrincipalFacts
from src.domain.identity.principal import ImplicitCredential, Principal, PrincipalId, TokenCredential
from src.domain.operation_resource import RepositoryResource, ResourceReference

MaskAction = Literal["read", "write"]
MASK_ACTIONS: tuple[MaskAction, ...] = ("read", "write")

#: The enterprise repository's name as a cell names it; an engagement is named by its own.
ENTERPRISE = m.ENTERPRISE
#: The kind whose cells are drawn per type as well.
ENTITY = "entity"


@dataclass(frozen=True, slots=True, order=True)
class Cell:
    """One collection of the grid. `space` is None for the repository as a whole; `artifact_type` is empty
    for every type of the kind."""

    repository: str
    space: str | None
    kind: str
    artifact_type: str = ""


def cell_key(cell: Cell) -> tuple[str, str, str, str]:
    """The order cells are listed in, wherever they are listed."""
    return (cell.repository, cell.space or "", cell.kind, cell.artifact_type)


def grid_cells(
    engagement: str | None, spaces: Iterable[str], kinds: Sequence[str], entity_types: Iterable[str] = (),
) -> tuple[Cell, ...]:
    """Every cell of the grid a backend serving `engagement` decides over: the enterprise baseline, the
    engagement as a whole, and each of its spaces, by kind — and for entities, by each type present too,
    so that who may read or write entities of a type is part of the mask (4.8)."""
    wholes = [ENTERPRISE] if engagement is None else [ENTERPRISE, engagement]
    places: list[tuple[str, str | None]] = [(repository, None) for repository in wholes]
    if engagement is not None:
        places += [(engagement, space) for space in sorted(set(spaces))]
    types = sorted(set(entity_types) - {""})
    cells = [Cell(repository, space, kind) for repository, space in places for kind in kinds]
    if ENTITY in kinds:
        cells += [Cell(repository, space, ENTITY, of_type) for repository, space in places for of_type in types]
    return tuple(cells)


def cell_of(reference: ResourceReference, engagement: str | None) -> Cell | None:
    """The cell a request about `reference` is decided as, or None where it is not about a collection —
    the same reading `policy_model.resource_entities` gives the engine."""
    if not isinstance(reference, RepositoryResource) or reference.kind is None:
        return None
    repository = ENTERPRISE if reference.scope == "enterprise" else (engagement or "")
    return Cell(repository, reference.space_id, reference.kind)


@dataclass(frozen=True, slots=True)
class MaskKey:
    engagement: str | None
    principal_id: PrincipalId
    #: `session`, `implicit`, or the digest of a token's scope: two credentials of one account differ here.
    credential: str
    activation_id: str
    epoch: str
    generation: int
    #: The spaces the grid was drawn over. A space declared or removed in the repository changes what
    #: there is to decide, with no write to the identity store to announce it.
    spaces: frozenset[str] = frozenset()
    #: The entity types the grid was drawn over: those present. A type that appears is decided anew.
    types: frozenset[str] = frozenset()

    @property
    def version(self) -> str:
        """The key as one opaque text: what a client's cached answer is bound to."""
        text = json.dumps([
            self.engagement, self.principal_id, self.credential, self.activation_id, self.epoch, self.generation,
            sorted(self.spaces), sorted(self.types),
        ])
        return hashlib.sha256(text.encode()).hexdigest()[:24]


def credential_ceiling(principal: Principal) -> str:
    """What of the credential bounds a mask, as text that differs whenever the bound does."""
    match principal.credential:
        case TokenCredential(scope=scope):
            record = json.dumps(scope.to_record(), sort_keys=True)
            return "token:" + hashlib.sha256(record.encode()).hexdigest()[:24]
        case ImplicitCredential():
            return "implicit"
        case _:
            return "session"


@dataclass(frozen=True, slots=True)
class ScopeMask:
    key: MaskKey
    readable: frozenset[Cell]
    writable: frozenset[Cell]
    #: Policies whose evaluation failed on some cell; those cells are denied.
    errors: tuple[str, ...] = ()
    valid_until: int | None = None

    def permits(self, action: MaskAction, cell: Cell) -> bool:
        return cell in (self.readable if action == "read" else self.writable)

    def types_withheld(self, action: MaskAction, repository: str, space: str | None) -> frozenset[str]:
        """The entity types of one place a policy keeps from `action` although the kind is permitted
        there: entities of them are not read, or not written, where the rest of the kind is."""
        if not self.permits(action, Cell(repository, space, ENTITY)):
            return frozenset()
        return frozenset(
            of_type for of_type in self.key.types
            if not self.permits(action, Cell(repository, space, ENTITY, of_type))
        )

    def valid_at(self, now: int) -> bool:
        return self.valid_until is None or now < self.valid_until


class GridAuthorizer(Protocol):
    """The policy adapter, asked about many cells of one principal at once."""

    @property
    def activation_id(self) -> str: ...

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[tuple[Cell, MaskAction], PolicyAnswer]: ...


def within_the_credential(principal: Principal, action: MaskAction, engagement: str | None, cell: Cell) -> bool:
    """The token ceiling of `authorization.decide`, for a cell: a token works in the engagements it names,
    writes only if made to, and in an engagement reaches only the spaces it names, where it names any. The
    baseline is no engagement's content and is in no space, so the spaces do not narrow it."""
    token = principal.token
    if token is None:
        return True
    scope = token.scope
    return (
        scope.admits_action(action) and engagement is not None and scope.admits_engagement(engagement)
        and (cell.repository == ENTERPRISE or scope.admits_space(cell.space))
    )


def compute_mask(
    principal: Principal,
    facts: PrincipalFacts,
    *,
    engagement: str | None,
    cells: Sequence[Cell],
    authorizer: GridAuthorizer,
) -> ScopeMask:
    """The mask of `principal` over `cells`, from `facts` alone — nothing else of the store is read."""
    answers = authorizer.answer_cells(principal.id, facts, cells)
    permitted: dict[MaskAction, set[Cell]] = {"read": set(), "write": set()}
    errors: set[str] = set()
    for (cell, action), answer in answers.items():
        errors.update(answer.errors)
        if answer.permitted and not answer.errors and within_the_credential(principal, action, engagement, cell):
            permitted[action].add(cell)
    return ScopeMask(
        key=MaskKey(
            engagement, principal.id, credential_ceiling(principal), authorizer.activation_id,
            facts.epoch, facts.generation, frozenset(cell.space for cell in cells if cell.space is not None),
            frozenset(cell.artifact_type for cell in cells if cell.artifact_type),
        ),
        readable=frozenset(permitted["read"]),
        writable=frozenset(permitted["write"]),
        errors=tuple(sorted(errors)),
        valid_until=facts.valid_until,
    )


class MaskCache:
    """Masks by key. Holds only the newest state of the store and the policy set: a mask of an earlier
    generation, epoch or activation can never be asked for again, so the first mask of a new one drops them."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._masks: dict[MaskKey, ScopeMask] = {}

    def get(self, key: MaskKey, now: int) -> ScopeMask | None:
        with self._lock:
            mask = self._masks.get(key)
        return mask if mask is not None and mask.valid_at(now) else None

    def put(self, mask: ScopeMask) -> None:
        state = (mask.key.activation_id, mask.key.epoch, mask.key.generation)
        with self._lock:
            if any(held.epoch == mask.key.epoch and held.generation > mask.key.generation for held in self._masks):
                return  # computed from a state the store has already left
            self._masks = {
                held: kept for held, kept in self._masks.items()
                if (held.activation_id, held.epoch, held.generation) == state
            }
            self._masks[mask.key] = mask

    def __len__(self) -> int:
        with self._lock:
            return len(self._masks)
