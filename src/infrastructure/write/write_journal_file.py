"""The write journal as it is kept: one JSON object per line, at `.arch-repo/write-journal.jsonl`.

The one reader and writer of the file. A published write appends its record (`journal_published_write`);
a save reads them (`read_journal`) and, once its commit is made, keeps what is still pending
(`keep_only`). Declared runtime state (`repo_layout.RUNTIME_STATE`), so no save stages it: it is what
a save is *about*, not part of what it commits.

Appending is a single write of one line, after the files are published. A crash in it can leave a
torn last line; reading passes over a line that does not parse, as it would a record that was never
written, because the record is the accepted loss and the save must not be refused for it.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Iterable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from src.application.access.acting import acting_attribution
from src.application.write_journal import WriteRecord, performed_operation
from src.domain.repository.repo_layout import ARCH_REPO, WRITE_JOURNAL
from src.infrastructure.runtime_state_ignore import ensure_runtime_state_ignored

logger = logging.getLogger(__name__)

def _journal(repo_root: Path) -> Path:
    return repo_root / ARCH_REPO / WRITE_JOURNAL


def journal_published_write(
    repo_root: Path, *, changed: Collection[str], maintained: Collection[str], kept: Collection[str],
) -> None:
    """Record a write whose files are published, for the save that commits them.

    The account is the commit's own attribution of the unit of work (`acting_attribution`); where there
    is none — a single-user process, the service's own work — the saver's commit is the whole of what
    is said, as its author line and its missing `Requested-by:` already say, and nothing is recorded.
    """
    attribution = acting_attribution()
    if attribution is None or not (changed or maintained):
        return
    record = WriteRecord(
        at=datetime.now(UTC).isoformat(timespec="seconds"), account=attribution.account,
        operation=performed_operation() or "write",
        changed=tuple(sorted(changed)), maintained=tuple(sorted(maintained)), kept=tuple(sorted(kept)),
    )
    path = _journal(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    ensure_runtime_state_ignored(repo_root)
    with path.open("a", encoding="utf-8") as journal:
        journal.write(_line(record))


def read_journal(repo_root: Path) -> list[WriteRecord]:
    path = _journal(repo_root)
    if not path.exists():
        return []
    records: list[WriteRecord] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(_record(json.loads(line)))
        except (AttributeError, KeyError, TypeError, ValueError):
            logger.warning("Write journal %s: line %d is not a record and is passed over", path, number)
    return records


def _record(data: dict[str, object]) -> WriteRecord:
    def text(key: str) -> str:
        value = data[key]
        if not isinstance(value, str):
            raise TypeError(key)
        return value

    def texts(key: str) -> tuple[str, ...]:
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(one, str) for one in value):
            raise TypeError(key)
        return tuple(value)

    return WriteRecord(
        at=text("at"), account=text("account"), operation=text("operation"),
        changed=texts("changed"), maintained=texts("maintained"), kept=texts("kept"),
    )


def keep_only(repo_root: Path, records: Iterable[WriteRecord]) -> None:
    """Replace the journal with `records`; remove it where there are none.

    Rewritten in place, not through a file beside it: anything else in `.arch-repo/` that a crash left
    behind would be content to the next save. What a torn rewrite loses is records of changes already
    committed or of changes still pending — the second the accepted loss above.
    """
    path = _journal(repo_root)
    kept = list(records)
    if not kept:
        path.unlink(missing_ok=True)
        return
    path.write_text("".join(_line(record) for record in kept), encoding="utf-8")


def _line(record: WriteRecord) -> str:
    return json.dumps(asdict(record), ensure_ascii=False, sort_keys=True) + "\n"
