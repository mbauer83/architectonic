"""Whose changes the working tree holds, until a save commits them.

A write changes the engagement's files and commits nothing; a save commits everything the tree holds,
authored by whoever saves. So between the two, who made a change is known only while it is being made.
The product keeps it: one record per published write, naming the account, the operation, the files it
changed as asked and the files it rewrote to keep the model consistent (`maintaining`). A save reads the
records whose files it commits and says, in its commit, whose work it carries and what was maintained
for whom.

These are the records and the two rules over them. Where they are kept is the infrastructure's
(`write_journal_file`), and the words a commit says them in are the commit's (`commit_trailers`).

What a record does not survive is accepted: it is written after its files are published, so a crash
between the two leaves a change without its record — attributed then to the saver alone — and never a
record of a change that did not happen.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class WriteRecord:
    """One published write: by whom, which operation, and what it changed — as paths relative to the
    repository root, which the commit is asked about by and which no commit message names."""

    at: str
    #: The account, as a commit names it (`CommitAttribution.account`).
    account: str
    #: The catalogue's id of the operation.
    operation: str
    #: What the write changed because it was asked to.
    changed: tuple[str, ...]
    #: What it rewrote as maintenance: content that named what the write changed.
    maintained: tuple[str, ...] = ()
    #: Diagrams the write left unchanged that refer to what it deleted: their own space's to deal with.
    kept: tuple[str, ...] = ()

    @property
    def paths(self) -> frozenset[str]:
        return frozenset((*self.changed, *self.maintained))


def carried_by(records: Iterable[WriteRecord], committed: Collection[str]) -> list[WriteRecord]:
    """The records whose changes `committed` — the paths of the commit being made — carries, each
    narrowed to those paths.

    A record none of whose paths is committed is a change the tree no longer holds as it was written —
    discarded, withdrawn, or written and then undone — and the commit does not carry it. One that keeps
    diagrams carries them while any of its own paths is committed: the diagrams are unchanged, and are in
    no commit.
    """
    within = set(committed)
    return [
        replace(
            record, changed=tuple(p for p in record.changed if p in within),
            maintained=tuple(p for p in record.maintained if p in within),
        )
        for record in records if record.paths & within
    ]


def still_pending(
    records: Iterable[WriteRecord], committed: Collection[str], uncommitted: Collection[str],
) -> list[WriteRecord]:
    """What is kept once a commit of `committed` has been made, where `uncommitted` is what the tree still
    holds that no commit has: a record that commit did not carry and whose change is still in the tree.
    A record it carried is consumed; one whose paths are neither is stale, and dropped."""
    within, waiting = set(committed), set(uncommitted)
    return [record for record in records if not record.paths & within and record.paths & waiting]


#: The catalogue operation the unit of work is performing; None outside one.
_PERFORMING: ContextVar[str | None] = ContextVar("performing", default=None)


@contextmanager
def performing(operation_id: str) -> Iterator[None]:
    """The unit of work performs `operation_id`. Bound where a job's principal is bound, from the job."""
    token = _PERFORMING.set(operation_id)
    try:
        yield
    finally:
        _PERFORMING.reset(token)


def performed_operation() -> str | None:
    return _PERFORMING.get()
