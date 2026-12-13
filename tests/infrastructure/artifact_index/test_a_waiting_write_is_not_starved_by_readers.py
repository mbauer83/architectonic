"""A write waiting for the index lock is not overtaken by reads that arrive after it.

The index lock admitted a new reader whenever no write was *in progress*, so a write had to wait for a
moment with no reader at all. A diagram's context reads the context of every element on it, one short
read each, and two of them in flight kept the count above zero between them: a table edit's index update
waited 0.4–0.9 s behind two context renders on an idle machine, and 7.9 s on a loaded one, which is past
what the page waits for. A waiting write now holds new readers back; a thread that already reads may
read again, or it would wait for a write that waits for it.

The interleavings are arranged, not raced: each step waits until the thread it started is either
through or parked on the lock's condition before the next one starts.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager

from src.infrastructure.artifact_index._rwlock import _RWLock

_WAIT_S = 10.0


class _ObservedCondition(threading.Condition):
    """The lock's own condition, saying which threads are parked on it."""

    def __init__(self) -> None:
        super().__init__(threading.Lock())
        self.parked: set[int] = set()

    def wait(self, timeout: float | None = None) -> bool:
        self.parked.add(threading.get_ident())
        try:
            return super().wait(timeout)
        finally:
            self.parked.discard(threading.get_ident())


def _observed_lock() -> tuple[_RWLock, _ObservedCondition]:
    lock = _RWLock()
    observed = _ObservedCondition()
    lock._cond = observed  # noqa: SLF001 — the injection point: the lock's waits become observable
    return lock, observed


def _until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + _WAIT_S
    while not condition():
        assert time.monotonic() < deadline, f"never reached: {what}"
        time.sleep(0.001)


class _Party(threading.Thread):
    """A thread that takes the lock once, says when it is in, and holds it until released."""

    def __init__(self, enter: Callable[[], AbstractContextManager[None]], name: str, order: list[str]) -> None:
        super().__init__(name=name, daemon=True)
        self._enter, self.inside, self.release, self._order = enter, threading.Event(), threading.Event(), order

    def run(self) -> None:
        with self._enter():
            self._order.append(self.name)
            self.inside.set()
            self.release.wait(_WAIT_S)

    def settled(self, observed: _ObservedCondition) -> bool:
        return self.inside.is_set() or self.ident in observed.parked


def test_a_reader_arriving_while_a_write_waits_queues_behind_it() -> None:
    lock, observed = _observed_lock()
    order: list[str] = []
    first = _Party(lock.reading, "first reader", order)
    first.start()
    assert first.inside.wait(_WAIT_S)

    writer = _Party(lock.writing, "writer", order)
    writer.start()
    _until(lambda: writer.ident in observed.parked, "the writer waits for the first reader")

    later = _Party(lock.reading, "later reader", order)
    later.start()
    _until(lambda: later.settled(observed), "the later reader is admitted or waits")
    assert not later.inside.is_set(), "a reader that arrived after a waiting write was let in ahead of it"

    first.release.set()
    assert writer.inside.wait(_WAIT_S)
    writer.release.set()
    assert later.inside.wait(_WAIT_S)
    later.release.set()
    for party in (first, writer, later):
        party.join(_WAIT_S)
    assert order == ["first reader", "writer", "later reader"]


def test_a_thread_already_reading_reads_again_while_a_write_waits() -> None:
    """Holding new readers back must not hold back the reader the write is waiting for."""
    lock, observed = _observed_lock()
    order: list[str] = []
    nested_in, go_nested = threading.Event(), threading.Event()

    def reads_twice() -> None:
        with lock.reading():
            order.append("outer read")
            go_nested.wait(_WAIT_S)
            with lock.reading():
                nested_in.set()
            order.append("reads done")

    reader = threading.Thread(target=reads_twice, daemon=True)
    reader.start()
    _until(lambda: order == ["outer read"], "the outer read is held")

    writer = _Party(lock.writing, "writer", order)
    writer.start()
    _until(lambda: writer.ident in observed.parked, "the writer waits for the reader")

    go_nested.set()
    _until(lambda: nested_in.is_set() or reader.ident in observed.parked, "the nested read is admitted or waits")
    assert nested_in.is_set(), "a thread already reading was held behind a write that waits for it"

    assert writer.inside.wait(_WAIT_S)
    writer.release.set()
    for thread in (reader, writer):
        thread.join(_WAIT_S)
    assert order == ["outer read", "reads done", "writer"]


def test_readers_proceed_together_when_no_write_waits() -> None:
    lock, _observed = _observed_lock()
    order: list[str] = []
    parties = [_Party(lock.reading, f"reader {n}", order) for n in range(3)]
    for party in parties:
        party.start()
    for party in parties:
        assert party.inside.wait(_WAIT_S), "readers with no write waiting were held back"
    for party in parties:
        party.release.set()
        party.join(_WAIT_S)
