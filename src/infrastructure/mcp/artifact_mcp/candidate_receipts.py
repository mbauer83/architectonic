"""What a candidate's read and its writes answer an agent: the record a page at a time, and what a call changed.

A candidate's record holds every operation it records, and a write answered the record whole: recording
one property on a candidate of ninety operations answered all ninety, as the first record of them did.
An apply answered every operation's standing, and a target state every generated operation beside them,
which a client put in a file because it was more than it takes as one result.

The read was no better off: a candidate of ninety operations is 54 KB as sent, over the budget of the one
tool that reads it, and the refusal could name nothing to ask less with. `operations_page` answers the
record's header whole and its operations a page at a time, in the order the candidate records them.

So a write answers its **summary** unless `detail='full'` asks for the whole answer, which is unchanged
and is what REST answers (a typed receipt an editor reads back; `detail`, like `fields`, trims what an
agent reads):

* a write of the record — create, record, edit, re-base — answers the operations the call added or
  changed, how many it removed, the header fields it changed, and how many operations and scoped
  entities the candidate now holds. The whole record is `candidate_read`'s.
* an application — apply, apply as a target state, the move into the baseline, the withdrawal — answers
  how many operations stand where, the standing rows that are neither written nor skipped (`drifted`,
  `conflicting`: the ones to act on), and how many operations it generated. Each operation's standing is
  `candidate_standing`'s, a page at a time, and the operations written are the operation record's
  (`artifact_get_operation`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from src.application.response_contract import Detail
from src.application.response_shaping import page_body
from src.domain.paging import PageRequest, page_after

#: The standings an application acts on without its author: written, or skipped as already there.
_SETTLED = frozenset({"applies", "already-there"})


def operations_of(record: Mapping[str, Any]) -> list[Any]:
    """The operations a candidate's record holds, as a read or a write answers them."""
    changes = record.get("changes")
    listed = changes.get("operations") if isinstance(changes, Mapping) else None
    return list(listed) if isinstance(listed, Sequence) else []


def operations_page(read: Mapping[str, Any], request: PageRequest) -> dict[str, Any]:
    """A candidate's read as a page: `record` without its operations, and those as `items`, in order."""
    record = read["record"]
    rows = list(enumerate(operations_of(record)))
    cut = page_after(rows, key=lambda row: (f"{row[0]:06d}",), limit=request.limit, cursor=request.cursor)
    changes = record.get("changes")
    beside = {key: value for key, value in changes.items() if key != "operations"} if changes else changes
    return {
        **read, "record": {**record, "changes": beside}, **page_body(cut),
        "items": [operation for _ordinal, operation in cut.items],
    }


def _header(record: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "changes"}


def record_receipt(before: Mapping[str, Any] | None, answered: Mapping[str, Any], detail: Detail) -> dict[str, Any]:
    """A record write's answer at `detail`: `answered` whole, or what it changed of `before` (the record as
    it was read before the write; None for a candidate the call created)."""
    if detail == "full":
        return dict(answered)
    record = answered["record"]
    earlier, now = operations_of(before or {}), operations_of(record)
    header_before = _header(before or {})
    scope = record.get("scope")
    return {
        "candidate": record.get("id"),
        "version": answered["version"],
        "outside_reach": answered.get("outside_reach", 0),
        "counts": {"operations": len(now), "scope": len(scope) if isinstance(scope, Sequence) else 0},
        "recorded": [operation for operation in now if operation not in earlier],
        "removed": sum(1 for operation in earlier if operation not in now),
        "changed": {key: value for key, value in _header(record).items() if header_before.get(key) != value},
    }


def application_receipt(answered: Mapping[str, Any], detail: Detail) -> dict[str, Any]:
    """An application's answer at `detail`: `answered` whole, or its standings counted, the rows to act on,
    and its generated operations counted."""
    if detail == "full":
        return dict(answered)
    standing = [row for row in answered.get("standing") or [] if isinstance(row, Mapping)]
    summary = {key: value for key, value in answered.items() if key not in {"standing", "operations"}}
    summary["standing_counts"] = dict(Counter(str(row.get("standing")) for row in standing))
    summary["standing"] = [row for row in standing if row.get("standing") not in _SETTLED]
    if "operations" in answered:
        summary["operation_count"] = len(answered["operations"])
    return summary
