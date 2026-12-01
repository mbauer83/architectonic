"""What a writer may write in the assurance store: nothing above their clearance.

Reading is bounded by the reader's ceiling (`exposure`); writing is bounded by the writer's clearance
alone (`access.clearance.AssuranceReach`). A write is held to it twice:

* the level it would give a record — a writer cleared for TLP:AMBER cannot create a TLP:RED node, or
  reclassify one to TLP:RED, which would put into the store what they could not then read back;
* the record it touches — one above the writer's clearance is not there for them, exactly as it is not
  there for a reader above whose ceiling it lies, so it is answered as not found.

Work nobody bound a reach for is the system's own and writes anything.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from src.application.assurance.reader_reach import SYSTEM_CLEARANCE, bound_reach
from src.domain.assurance.classification import exceeds_ceiling, record_tlp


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


def within_reach(record: Mapping[str, object] | None) -> bool:
    """Whether `record` exists for the current writer: it is there, and not above their clearance."""
    return record is not None and may_classify(record_tlp(record))


def edge_within_reach(store: NodeLookup, edge: Mapping[str, object]) -> bool:
    """Whether an edge exists for the current writer: both its ends do."""
    return all(within_reach(store.get_node(str(edge.get(end, "")))) for end in ("source_id", "target_id"))


def above_clearance_message(tlp: str | None) -> str:
    return (
        f"{tlp or 'This level'} is above your clearance ({write_clearance() or 'none'}). A record can be "
        "classified only as high as its writer is cleared to read."
    )
