"""Readers-writer lock for the artifact index, with writer priority.

Concurrent readers, exclusive writers, and a waiting writer holds back readers that arrive after it.
Without that, a write waited for a moment with no reader at all, and reads that overlap one another
never leave one: a diagram's context reads the context of every element on it, one short read each, and
two of them in flight held a table edit's index update for most of a second on an idle machine and for
eight on a loaded one. The workspace gate learned the same thing earlier (`mutation_gate.reading`).

A thread that already reads may read again while a writer waits; the writer is waiting for that thread,
so holding it back would hold both forever.
"""

from __future__ import annotations

import threading
import weakref
from contextlib import contextmanager
from typing import Iterator

#: Every live lock, so "does this thread hold an index write?" can be answered from the locks
#: themselves. A weak set: an index that goes away takes its lock's answer with it.
_LIVE_LOCKS: "weakref.WeakSet[_RWLock]" = weakref.WeakSet()


def current_thread_holds_index_write() -> bool:
    """Whether the calling thread is the writer of any live index lock.

    The single source of truth for lock-order enforcement. It replaces a thread-local flag that
    *mirrored* this state: the mirror was set and cleared by the same acquire/release pair, so a
    missed clear left a pooled worker permanently poisoned, and a lock acquired on one thread while
    the gate was requested on another read a clean flag and let a genuine inversion through. Asking
    the lock cannot diverge from what the lock knows.
    """
    ident = threading.get_ident()
    return any(lock.is_write_held_by(ident) for lock in list(_LIVE_LOCKS))


class _RWLock:
    """Allows concurrent reads, exclusive writes."""

    def __init__(self) -> None:
        self._cond = threading.Condition(threading.Lock())
        self._readers = 0
        #: Read holds per thread, so a thread already reading is not held behind a waiting writer.
        self._reads_held: dict[int, int] = {}
        self._writers_waiting = 0
        self._writing = False
        self._writer_ident: int | None = None
        _LIVE_LOCKS.add(self)

    def is_write_held_by(self, ident: int) -> bool:
        """Whether *ident* is the thread currently holding WRITE.

        Answered under the same condition that sets it, so the answer cannot be read half-written.
        The caller holds nothing when it asks — the check runs before any gate acquisition — so
        taking the condition here orders against nothing.
        """
        with self._cond:
            return self._writing and self._writer_ident == ident

    @contextmanager
    def reading(self) -> Iterator[None]:
        ident = threading.get_ident()
        with self._cond:
            if ident not in self._reads_held:
                while self._writing or self._writers_waiting > 0:
                    self._cond.wait()
            self._reads_held[ident] = self._reads_held.get(ident, 0) + 1
            self._readers += 1
        try:
            yield
        finally:
            with self._cond:
                self._readers -= 1
                if (held := self._reads_held[ident] - 1) > 0:
                    self._reads_held[ident] = held
                else:
                    del self._reads_held[ident]
                if self._readers == 0:
                    self._cond.notify_all()

    @contextmanager
    def writing(self) -> Iterator[None]:
        with self._cond:
            self._writers_waiting += 1
            try:
                while self._writing or self._readers > 0:
                    self._cond.wait()
            except BaseException:
                # Readers held back for this writer park on the same condition: one interrupted while
                # waiting must not leave them there.
                self._writers_waiting -= 1
                self._cond.notify_all()
                raise
            self._writers_waiting -= 1
            self._writing = True
            self._writer_ident = threading.get_ident()
        try:
            yield
        finally:
            with self._cond:
                self._writing = False
                self._writer_ident = None
                self._cond.notify_all()
