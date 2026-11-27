"""The revocation journal: one JSON object per line, appended and flushed to disk before the store commits.

It lives apart from the identity store — on its own volume in a deployment — so that restoring the store
from a backup cannot also bring back what was revoked after that backup. Entries name accounts, tokens and
groups by their opaque ids and nothing else.

A line that cannot be read stops the reader. A journal that silently skipped a damaged line would let the
revocation on it lapse at the next restore.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Mapping
from pathlib import Path

from src.application.identity.ports import JournalEntry
from src.infrastructure.atomic_file import write_atomic

JOURNAL_FILE = "revocations.jsonl"


class JournalUnreadable(RuntimeError):
    """A journal line is not an entry this reader wrote."""


def _entry(line: str, number: int, path: Path) -> JournalEntry:
    try:
        record = json.loads(line)
        subject = record["subject"]
        if not isinstance(subject, dict) or not all(isinstance(value, str) for value in subject.values()):
            raise TypeError("subject")
        return JournalEntry(
            sequence=int(record["sequence"]), at=int(record["at"]), kind=str(record["kind"]), subject=subject,
            generation=int(record["generation"]), epoch=str(record["epoch"]),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise JournalUnreadable(f"{path}, line {number}, is not a journal entry ({type(exc).__name__}).") from exc


def _line(entry: JournalEntry) -> str:
    record = {
        "sequence": entry.sequence, "at": entry.at, "kind": entry.kind, "subject": dict(entry.subject),
        "generation": entry.generation, "epoch": entry.epoch,
    }
    return json.dumps(record, sort_keys=True) + "\n"


class JsonlRevocationJournal:
    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = directory / JOURNAL_FILE
        self._lock = threading.Lock()

    def entries(self) -> tuple[JournalEntry, ...]:
        with self._lock:
            return self._read()

    def _read(self) -> tuple[JournalEntry, ...]:
        if not self.path.exists():
            return ()
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return tuple(_entry(line, number, self.path) for number, line in enumerate(lines, start=1) if line.strip())

    def append(
        self, *, at: int, kind: str, subject: Mapping[str, str], generation: int, epoch: str,
    ) -> JournalEntry:
        with self._lock:
            existing = self._read()
            entry = JournalEntry(
                sequence=(existing[-1].sequence + 1) if existing else 1,
                at=at, kind=kind, subject=dict(subject), generation=generation, epoch=epoch,
            )
            descriptor = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(descriptor, _line(entry).encode())
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            return entry

    def drop_before(self, at: int) -> int:
        """Remove entries older than `at`, keeping the newest whatever its age: it carries the high-water mark."""
        with self._lock:
            existing = self._read()
            kept = tuple(entry for entry in existing[:-1] if entry.at >= at) + existing[-1:]
            if len(kept) != len(existing):
                write_atomic(self.path, "".join(_line(entry) for entry in kept))
            return len(existing) - len(kept)
