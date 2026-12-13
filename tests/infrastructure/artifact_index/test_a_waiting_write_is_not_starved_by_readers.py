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
from pathlib import Path

import pytest

from src.domain.ontology_representation.artifact_types import RepoMount
from src.infrastructure.artifact_index._rwlock import _RWLock
from src.infrastructure.artifact_index.service import ArtifactIndex

from ._combined_fixtures import build_two_repo_fixture, write_entity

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


def test_an_entity_context_read_does_not_hold_the_index_while_it_resolves_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The context of an element names each of its connections by repository path, which asks the filesystem.

    That was done under the index's read lock, once per connection. A waiting writer holds new readers back
    until every read in flight has finished, so one slow context read held a write and every render behind
    it: a picture's context reads the context of every element on it, and with several of those in flight
    they took 12-19 s instead of under two, and the stress-analysis canvas missed its wait. Reading the
    rows needs the lock; telling their paths does not.

    The path is held mid-resolution here, and a write must still commit while it is.
    """
    from src.infrastructure.artifact_index import _sqlite_queries as queries  # noqa: PLC0415


    engagement, enterprise = build_two_repo_fixture(tmp_path)
    index = ArtifactIndex([
        RepoMount(root=engagement, scope="engagement", engagement_label="ENG"),
        RepoMount(root=enterprise, scope="enterprise", engagement_label="ENG"),
    ])
    try:
        index.refresh()
        connected = next(
            entity_id for entity_id in sorted(index.entity_ids())
            if (context := index.read_entity_context(entity_id)) is not None
            and any(context["connections"].values())
        )
        resolving, resolved = threading.Event(), threading.Event()
        original = queries.repository_path

        def held_resolution(path: Path, roots: object) -> str:
            if threading.current_thread().name == "context reader":
                resolving.set()
                resolved.wait(_WAIT_S)
            return original(path, roots)  # type: ignore[arg-type]

        monkeypatch.setattr(queries, "repository_path", held_resolution)
        reader = threading.Thread(target=index.read_entity_context, args=(connected,), name="context reader")
        reader.start()
        assert resolving.wait(_WAIT_S), "the context read never reached a connection's path"

        written = threading.Event()
        changed = engagement / "model" / "motivation" / "requirement" / "REQ@8.engNew.engNew.md"
        write_entity(changed, "REQ@8.engNew.engNew", "Written while a context resolves its paths")
        writer = threading.Thread(target=lambda: (index.apply_file_changes([changed]), written.set()))
        writer.start()
        committed = written.wait(2.0)
        resolved.set()
        reader.join(_WAIT_S)
        writer.join(_WAIT_S)
        assert committed, "a write waited for a context read to resolve its paths under the index lock"
    finally:
        index.close()
