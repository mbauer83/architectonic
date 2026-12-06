"""What a writer may write in the assurance store: nothing above their clearance.

Reading is bounded by the reader's ceiling (`exposure`); writing is bounded by the writer's clearance
alone (`access.clearance.AssuranceReach`). A write is held to it twice:

* the level it would give a record — a writer cleared for TLP:AMBER cannot create a TLP:RED node, or
  reclassify one to TLP:RED, which would put into the store what they could not then read back;
* the record it touches — one above the writer's clearance is not there for them, exactly as it is not
  there for a reader above whose ceiling it lies, so it is answered as not found.

A write is held to the engagements as well (7.5). What it makes is recorded under the engagement the
request addressed; a record of an engagement the writer does not read is not there for them; an edge joins
records of one engagement only, and an architecture reference is registered only from the engagement of the
record it is made for — the repository it names is that engagement's.

Work nobody bound a reach for is the system's own and writes anything.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Protocol

from src.application.assurance.reader_reach import SYSTEM_CLEARANCE, bound_reach
from src.domain.assurance.classification import exceeds_ceiling, record_tlp, sees_part_of_the_store

if TYPE_CHECKING:
    from src.application.assurance.mutations import MutationRejected


class NodeLookup(Protocol):
    def get_node(self, node_id: str) -> dict[str, Any] | None: ...


def write_clearance() -> str | None:
    """The most sensitive level the current unit of work may write; None where it may write none."""
    bound = bound_reach()
    return bound.clearance if bound is not None else SYSTEM_CLEARANCE


def may_classify(tlp: str | None) -> bool:
    """Whether the current writer may give a record the level `tlp`; an unknown level ranks as TLP:RED."""
    clearance = write_clearance()
    return clearance is not None and not exceeds_ceiling(tlp, clearance)


def writes_with_a_limited_view() -> bool:
    """Whether the current writer may be shown less than the store holds, as a reader with their clearance is."""
    return sees_part_of_the_store(write_clearance())


def within_reach(record: Mapping[str, object] | None) -> bool:
    """Whether `record` exists for the current writer: it is there, not above their clearance, and of an
    engagement they read."""
    return record is not None and may_classify(record_tlp(record)) and of_a_read_engagement(record)


def of_a_read_engagement(record: Mapping[str, object] | None) -> bool:
    """Whether `record` exists for the current writer by its engagement alone: it is there, and of an
    engagement they read. What a record carrying no level of its own — a group — is held to."""
    bound = bound_reach()
    return record is not None and (bound is None or bound.reads(record.get("engagement")))


def of_one_engagement(first: Mapping[str, object], second: Mapping[str, object]) -> bool:
    """Whether `first` and `second` belong to the same engagement for the current unit of work."""
    return engagement_of(first) == engagement_of(second)


def written_engagement() -> str | None:
    """The engagement what the current unit of work makes is recorded under: the one its request addressed;
    None for the system's own work."""
    bound = bound_reach()
    return bound.engagement if bound is not None else None


def engagement_of(record: Mapping[str, object]) -> str | None:
    """The engagement `record` belongs to for the current unit of work (`AssuranceReach.engagement_of`)."""
    bound = bound_reach()
    recorded = record.get("engagement")
    if bound is None:
        return str(recorded) if recorded else None
    return bound.engagement_of(recorded)


def edge_engagement(source: Mapping[str, object], target: Mapping[str, object]) -> tuple[bool, str | None]:
    """Whether an edge may join `source` and `target` here, and the engagement it is recorded under: both
    ends of one engagement, and that the engagement the request addressed where it addressed one."""
    ends = {engagement_of(source), engagement_of(target)}
    here = written_engagement()
    if len(ends) != 1 or (here is not None and ends != {here}):
        return False, None
    return True, ends.pop()


def referenced_from_its_engagement(record: Mapping[str, object]) -> bool:
    """Whether an architecture reference for `record` is registered from its own engagement's address."""
    here = written_engagement()
    return here is None or engagement_of(record) == here


def refused_across_engagements(field: str, value: str) -> MutationRejected:
    """The refusal of a write that would join two engagements' records (422 on `field`)."""
    from src.application.assurance.mutations import MutationRejected  # noqa: PLC0415 — mutations imports this

    return MutationRejected(field=field, value=value, message=(
        f"{value} belongs to another engagement than this one. Assurance records are kept per engagement: an "
        "edge joins records of one engagement, and an architecture reference is made from the engagement "
        "whose repository it names."
    ))


def edge_within_reach(store: NodeLookup, edge: Mapping[str, object]) -> bool:
    """Whether an edge exists for the current writer: both its ends do."""
    return all(within_reach(store.get_node(str(edge.get(end, "")))) for end in ("source_id", "target_id"))


def above_clearance_message(tlp: str | None) -> str:
    return (
        f"{tlp or 'This level'} is above your clearance ({write_clearance() or 'none'}). A record can be "
        "classified only as high as its writer is cleared to read."
    )
