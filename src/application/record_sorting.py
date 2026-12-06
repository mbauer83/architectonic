"""Server-side ordering of browsable artifact records.

Browse lists are paged, so the order has to be decided over the *whole* filtered population before a
page is cut — a client-side sort of one page would silently reorder 50 of 500 rows and read as if it
had ordered everything.

The order is a key, not only a sorted list, because a page is continued after a key
(`src.domain.paging`): the key must be total — every record a different one — and the list must run
through it in one direction. Ties break on the artifact id, and a record without the sorted field
sorts **last in both directions**: "unknown" is not "oldest", and a reversed sort should not lead with
a column of blanks. The presence marker that does this flips with the direction, so the one key still
runs one way.

Only fields the record itself carries are sortable here. Derived, page-scoped columns (a connection
count computed after the page is cut) are deliberately not in the allow-list: the caller sorts those
itself and says so in its UI. An unknown or absent sort orders by artifact id.

Every list a reader pages through — entities, documents, diagrams over REST, and the mixed artifact
list over MCP — is ordered and narrowed to "changed since" by `ordered_listing`, each with its own
field map, so that a sort or a change window means the same on every surface.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

from src.application.artifact_order import Identified
from src.domain.paging import Direction, SortKey

SortOrder = Literal["asc", "desc"]

ENTITY_SORT_ATTRS: Mapping[str, str] = {
    "name": "name",
    "type": "artifact_type",
    "artifact_type": "artifact_type",
    "status": "status",
    "domain": "domain",
    "last_updated": "last_updated",
}
"""Requestable sort field → `EntityRecord` attribute. `type` is accepted alongside the
serialized name `artifact_type` because that is the browse column's label."""

ENTITY_SORT_FIELDS = frozenset(ENTITY_SORT_ATTRS)

#: The same names over a document: its name is its title, its type its document type.
DOCUMENT_SORT_ATTRS: Mapping[str, str] = {
    "name": "title", "title": "title", "type": "doc_type", "doc_type": "doc_type", "status": "status",
    "last_updated": "last_updated",
}
#: The same names over a diagram.
DIAGRAM_SORT_ATTRS: Mapping[str, str] = {
    "name": "name", "type": "diagram_type", "diagram_type": "diagram_type", "status": "status",
    "last_updated": "last_updated",
}
#: The same names over the mixed artifact summaries the MCP list answers.
SUMMARY_SORT_ATTRS: Mapping[str, str] = {
    "name": "name", "type": "artifact_type", "artifact_type": "artifact_type", "status": "status",
    "record_type": "record_type", "last_updated": "last_updated",
}

#: Present before missing, whichever way the order runs.
_PRESENCE: dict[Direction, tuple[str, str]] = {"ascending": ("0", "1"), "descending": ("1", "0")}

#: How every artifact records when it was last written: UTC, to the second, so the text orders as time.
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class RecordOrder[R: Identified]:
    """A total order over records: the key each record sits at, and which way the list runs."""

    key: Callable[[R], SortKey]
    direction: Direction

    def sorted(self, records: Sequence[R]) -> list[R]:
        return sorted(records, key=self.key, reverse=self.direction == "descending")


def _by_id(record: Identified) -> SortKey:
    return (record.artifact_id,)


def record_order[R: Identified](
    sort: str | None, order: str | None = "asc", *, fields: Mapping[str, str],
) -> RecordOrder[R]:
    """The order `sort` and `order` ask for over records whose sortable fields *fields* names."""
    attribute = fields.get(sort or "")
    if attribute is None:
        return RecordOrder(_by_id, "ascending")
    direction: Direction = "descending" if (order or "asc").lower() == "desc" else "ascending"
    present, missing = _PRESENCE[direction]

    def key(record: R) -> SortKey:
        value = getattr(record, attribute, None)
        if value is None:
            return (missing, "", record.artifact_id)
        return (present, str(value).casefold(), record.artifact_id)

    return RecordOrder(key, direction)


def entity_order(sort: str | None, order: str | None = "asc") -> RecordOrder:
    """The order `sort` and `order` ask for: by a native field, newest-first when `order` is desc."""
    return record_order(sort, order, fields=ENTITY_SORT_ATTRS)


def sort_entity_records[R: Identified](
    records: Sequence[R],
    sort: str | None,
    order: str | None = "asc",
) -> list[R]:
    """*records* in the order `entity_order` describes."""
    return entity_order(sort, order).sorted(records)


def since_stamp(updated_since: str) -> str:
    """*updated_since* as the stamp an artifact records, for comparing with one.

    A date means its first second; a time with an offset is taken to UTC, and one without is read as
    UTC, which is what every stamp is. Anything else is refused rather than read as "no window".
    """
    text = updated_since.strip()
    try:
        moment = (
            datetime.combine(date.fromisoformat(text), datetime.min.time())
            if len(text) == 10 else datetime.fromisoformat(text)
        )
    except ValueError:
        raise ValueError(
            f"updated_since {updated_since!r} is not a date or time: give YYYY-MM-DD or "
            "YYYY-MM-DDTHH:MM:SSZ."
        ) from None
    as_utc = moment.astimezone(UTC) if moment.tzinfo is not None else moment
    return as_utc.strftime(_STAMP)


def ordered_listing[R: Identified](
    records: Sequence[R],
    *,
    fields: Mapping[str, str],
    sort: str | None = None,
    order: str | None = "asc",
    updated_since: str | None = None,
) -> tuple[list[R], RecordOrder[R]]:
    """The records a list shows, in the order it shows them, and that order for cutting a page.

    `updated_since` keeps what was written at or after that moment. A record that carries no stamp
    is left out of a window: when it changed is not known, and "unknown" does not mean "recently".
    """
    kept = list(records)
    if updated_since:
        since = since_stamp(updated_since)
        kept = [r for r in kept if (stamp := getattr(r, "last_updated", None)) and str(stamp) >= since]
    ordering: RecordOrder[R] = record_order(sort, order, fields=fields)
    return ordering.sorted(kept), ordering
