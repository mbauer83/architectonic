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
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.paging import Direction, SortKey

SortOrder = Literal["asc", "desc"]

_ENTITY_SORT_ATTRS: dict[str, str] = {
    "name": "name",
    "type": "artifact_type",
    "artifact_type": "artifact_type",
    "status": "status",
    "domain": "domain",
    "last_updated": "last_updated",
}
"""Requestable sort field → `EntityRecord` attribute. `type` is accepted alongside the
serialized name `artifact_type` because that is the browse column's label."""

ENTITY_SORT_FIELDS = frozenset(_ENTITY_SORT_ATTRS)

#: Present before missing, whichever way the order runs.
_PRESENCE: dict[Direction, tuple[str, str]] = {"ascending": ("0", "1"), "descending": ("1", "0")}


@dataclass(frozen=True)
class RecordOrder:
    """A total order over entity records: the key each record sits at, and which way the list runs."""

    key: Callable[[EntityRecord], SortKey]
    direction: Direction

    def sorted(self, records: Sequence[EntityRecord]) -> list[EntityRecord]:
        return sorted(records, key=self.key, reverse=self.direction == "descending")


def _by_id(record: EntityRecord) -> SortKey:
    return (record.artifact_id,)


def entity_order(sort: str | None, order: str | None = "asc") -> RecordOrder:
    """The order `sort` and `order` ask for: by a native field, newest-first when `order` is desc."""
    attribute = _ENTITY_SORT_ATTRS.get(sort or "")
    if attribute is None:
        return RecordOrder(_by_id, "ascending")
    direction: Direction = "descending" if (order or "asc").lower() == "desc" else "ascending"
    present, missing = _PRESENCE[direction]

    def key(record: EntityRecord) -> SortKey:
        value = getattr(record, attribute)
        if value is None:
            return (missing, "", record.artifact_id)
        return (present, str(value).casefold(), record.artifact_id)

    return RecordOrder(key, direction)


def sort_entity_records(
    records: Sequence[EntityRecord],
    sort: str | None,
    order: str | None = "asc",
) -> list[EntityRecord]:
    """*records* in the order `entity_order` describes."""
    return entity_order(sort, order).sorted(records)
