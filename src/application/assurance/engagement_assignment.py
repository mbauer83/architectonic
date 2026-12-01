"""Giving the assurance items no engagement was recorded for to one engagement (7.5).

Items made before analyses, nodes and edges recorded their engagement have none. While exactly one engagement
is served, the store gives them that engagement when it opens — written, once and for good, so attaching a
second engagement later leaves them where they were (`sole_engagement`, applied by each store's upgrade on
open, and before a second engagement is attached). Where several are served nothing is written: such items
are read only by a principal who reads every engagement served, until a system administrator gives them to
one here. Only items with no engagement are changed: an item's recorded engagement is never moved.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass

from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.assurance.classification import record_tlp

#: Asked by a store when it opens: the engagement its unassigned items are given, or None to give them none.
SoleEngagement = Callable[[], str | None]


def sole_engagement(served: Sequence[str]) -> str | None:
    """The engagement an item that records none belongs to: the one served, where exactly one is."""
    return served[0] if len(served) == 1 else None


def no_engagement() -> None:
    """What a store opened outside a backend serving engagements gives its unassigned items: nothing."""
    return None


def assign_to_the_sole_engagement(store: ConfidentialAssuranceStore, served: Sequence[str]) -> int:
    """Give the unassigned items to the one engagement served; nothing where the store is locked or several
    (or none) are served. Idempotent: an assigned item is never touched again."""
    engagement = sole_engagement(served)
    if engagement is None or not store.is_unlocked():
        return 0
    return store.assign_unassigned(engagement)


@dataclass(frozen=True)
class Assigned:
    """What one assignment did. `assigned` counts the analyses and nodes given the engagement, `edges_assigned`
    the edges between them, and `outside_view` the analyses and nodes that record none and are above what the
    caller may read — left as they were, and not named."""

    engagement: str
    assigned: int
    edges_assigned: int
    outside_view: int


@dataclass(frozen=True)
class AssignmentLocked:
    """The store is not unlocked."""


@dataclass(frozen=True)
class NotServed:
    """The engagement named is not one this server serves."""

    engagement: str


def assign_unassigned(
    store: ConfidentialAssuranceStore, engagement: str, *,
    served: Collection[str], admits: Callable[[str | None], bool],
) -> Assigned | AssignmentLocked | NotServed:
    """Give `engagement` the analyses and nodes that record none and that the caller may read — `admits` is the
    caller's own exposure ceiling, asked of each item's level (an item with no engagement has none to read it
    by) — and the edges with none whose two ends are both of `engagement` and both within that view. What is
    above the caller's view is left unassigned and only counted: nobody assigns what they cannot see."""
    if not store.is_unlocked():
        return AssignmentLocked()
    if engagement not in served:
        return NotServed(engagement)
    unassigned = [
        (item, key)
        for items, key in ((store.list_analyses(), "analysis_id"), (store.list_nodes(), "node_id"))
        for item in items if records_no_engagement(item)
    ]
    in_view = {str(item[key]) for item, key in unassigned if admits(record_tlp(item))}
    assigned = store.assign_unassigned(engagement, only=in_view) if in_view else 0
    ends = {
        str(node["node_id"]) for node in store.list_nodes()
        if node.get("engagement") == engagement and admits(record_tlp(node))
    }
    edges = {
        str(edge["edge_id"]) for edge in store.list_edges()
        if records_no_engagement(edge) and str(edge.get("source_id")) in ends and str(edge.get("target_id")) in ends
    }
    edges_assigned = store.assign_unassigned(engagement, only=edges) if edges else 0
    return Assigned(engagement, assigned, edges_assigned, outside_view=len(unassigned) - len(in_view))


def records_no_engagement(record: Mapping[str, object]) -> bool:
    """Whether `record` — an analysis, node or edge — is one `assign_unassigned` would give an engagement."""
    return not record.get("engagement")
