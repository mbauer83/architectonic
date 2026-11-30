"""What a change of identity — a role taken away, a member removed, an account disabled — would change
in what each account may read and write, worked out without making it.

The change is made for real, in a transaction of the identity store, by the very use case that would
make it; every account's access is evaluated before and after; and the transaction is rolled back. So a
preview cannot disagree with the change it previews about what the change is: there is no second
description of it to keep in step.

Two things a use case does besides changing the store must not happen for a change that is not made.
The revocation journal is appended to inside the transaction — an entry for a revocation that was rolled
back would put the journal ahead of the store — so the use case is handed an identity whose journal
takes nothing. And it is handed a store whose transactions are the one already open, so that a change
made of several use cases is previewed as one and nothing commits on the way.

A use case that refuses refuses here as well: the preview of a change that would not be made is its
refusal.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace

from src.application.access.activation import (
    MaskChange,
    Pair,
    PolicyEngine,
    account_subjects,
    pair_key,
    permitted_over,
)
from src.application.access.scope_mask import Cell, cell_key
from src.application.identity.context import Identity
from src.application.identity.ports import IdentityChange, JournalEntry


@dataclass(frozen=True, slots=True)
class IdentityChangePreview:
    """What each account would gain and lose. `digest` names exactly this outcome of exactly this change."""

    gained: tuple[MaskChange, ...]
    lost: tuple[MaskChange, ...]
    digest: str


class _Discarded(Exception):
    """Raised inside the transaction of a preview so that the store rolls it back."""


class _NoJournal:
    """The journal of a change that is not made: it takes nothing and holds nothing."""

    def append(self, *, at: int, kind: str, subject: Mapping[str, str], generation: int, epoch: str) -> JournalEntry:
        return JournalEntry(sequence=0, at=at, kind=kind, subject=subject, generation=generation, epoch=epoch)

    def entries(self) -> tuple[JournalEntry, ...]:
        return ()

    def drop_before(self, at: int) -> int:
        return 0


@dataclass(frozen=True, slots=True)
class _OpenTransaction:
    """A store whose every transaction is the one a preview holds open."""

    change: IdentityChange

    @contextmanager
    def writing(self) -> Iterator[IdentityChange]:
        yield self.change

    @contextmanager
    def reading(self) -> Iterator[IdentityChange]:
        yield self.change


class _HeldJournal:
    """The journal of changes made as one: what is appended is held until all of them have been made."""

    def __init__(self) -> None:
        self.held: list[JournalEntry] = []

    def append(self, *, at: int, kind: str, subject: Mapping[str, str], generation: int, epoch: str) -> JournalEntry:
        entry = JournalEntry(sequence=0, at=at, kind=kind, subject=subject, generation=generation, epoch=epoch)
        self.held.append(entry)
        return entry

    def entries(self) -> tuple[JournalEntry, ...]:
        return ()

    def drop_before(self, at: int) -> int:
        return 0


def made_as_one(identity: Identity, make: Callable[[Identity], object]) -> str:
    """Make several identity changes as one: all of them, or — where `make` raises — none. Answers the
    batch's id, which every record of it carries.

    `make` is handed an identity whose transactions are a single one, as a preview is. What the use
    cases write to the revocation journal is held back until every one of them has gone through, and
    written just before the transaction commits: a batch that fails at its fifth change leaves neither
    four changes in the store nor four entries in the journal. Each journal entry names the batch, and
    each row of the assignment history it wrote is filed under it.
    """
    batch = f"chb_{secrets.token_hex(8)}"
    with identity.store.writing() as change:
        before = max((row.sequence for row in change.assignment_history()), default=0)
        journal = _HeldJournal()
        make(replace(identity, store=_OpenTransaction(change), journal=journal))  # type: ignore[arg-type]
        change.mark_batch(batch, tuple(row.sequence for row in change.assignment_history() if row.sequence > before))
        for entry in journal.held:
            identity.journal.append(
                at=entry.at, kind=entry.kind, subject={**entry.subject, "batch": batch}, generation=entry.generation,
                epoch=entry.epoch,
            )
    return batch


def digest_of(named: str, gained: Sequence[MaskChange], lost: Sequence[MaskChange]) -> str:
    """A name for one outcome of one change: `named` says which change, the rest what it would do."""
    def listed(changes: Sequence[MaskChange]) -> list[list[str]]:
        return [[change.subject, *cell_key(change.cell), change.action] for change in changes]

    return hashlib.sha256(json.dumps([named, listed(gained), listed(lost)]).encode()).hexdigest()[:24]


def preview_of(
    identity: Identity, make: Callable[[Identity], object], *, named: str, engine: PolicyEngine,
    cells: Sequence[Cell], now: int,
) -> IdentityChangePreview:
    """What `make` — one or more identity use cases, given the identity to act on — would change in what
    each account is permitted over `cells`, under `engine`. Nothing is changed.

    `named` identifies the change, so that the digest of a preview is not the digest of another change
    that happens to move the same access. Whatever `make` raises is raised here.
    """
    held: list[IdentityChangePreview] = []
    try:
        with identity.store.writing() as change:
            before = dict(_permitted(engine, change, cells, now))
            make(replace(identity, store=_OpenTransaction(change), journal=_NoJournal()))  # type: ignore[arg-type]
            after = dict(_permitted(engine, change, cells, now))
            # An account that can no longer be used is permitted nothing; one that now can is new.
            everyone, nothing = sorted({*before, *after}), frozenset[Pair]()
            gained = tuple(
                MaskChange(who, cell, action) for who in everyone
                for cell, action in sorted(after.get(who, nothing) - before.get(who, nothing), key=pair_key)
            )
            lost = tuple(
                MaskChange(who, cell, action) for who in everyone
                for cell, action in sorted(before.get(who, nothing) - after.get(who, nothing), key=pair_key)
            )
            held.append(IdentityChangePreview(gained, lost, digest_of(named, gained, lost)))
            raise _Discarded
    except _Discarded:
        pass
    return held[0]


def _permitted(
    engine: PolicyEngine, view: IdentityChange, cells: Sequence[Cell], now: int,
) -> Iterator[tuple[str, frozenset[Pair]]]:
    """Each usable account, by id, with what it is permitted."""
    permitted, _errors = permitted_over(engine, account_subjects(view, now), cells)
    for subject, pairs in permitted:
        yield subject.principal_id, frozenset(pairs)
