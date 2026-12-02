"""Giving the assurance items no engagement was recorded for to one engagement (7.5).

Items made before analyses, nodes and edges recorded their engagement have none, and so have the groups that
file analyses, made before groups recorded theirs. While exactly one engagement
is served, the store gives them that engagement when it opens — written, once and for good, so attaching a
second engagement later leaves them where they were (`sole_engagement`, applied by each store's upgrade on
open, and before a second engagement is attached). Where several are served nothing is written: such items
are read only by a principal who reads every engagement served, until a system administrator gives them to
one here. Only items with no engagement are changed: an item's recorded engagement is never moved.

The security records the store holds beside them — security-signal snapshots and VEX assessments — record their
engagement since 0.13.0 too, and are given one by the same act, under the same rule.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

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


class SnapshotListing(Protocol):
    """The security-signal snapshots, each with its level and the engagement it records, if any."""

    def list_snapshots(self) -> list[dict[str, Any]]: ...


class AssessmentListing(Protocol):
    """The VEX assessment revisions that record no engagement, each with its level."""

    def list_unassigned_assessments(self) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class SecurityRecords:
    """Where the store holds security records — the SQLCipher store does, the others do not."""

    snapshots: SnapshotListing
    assessments: AssessmentListing


@dataclass(frozen=True)
class AssignmentPlan:
    """What one assignment gives `engagement`, by kind, all within the caller's view; and how many records with
    no engagement are above that view, left as they are and not named. A snapshot's components and findings
    are read with its engagement, so assigning the snapshot assigns them. A group carries no level, so every
    group with no engagement is within view."""

    engagement: str
    groups: frozenset[str]
    items: frozenset[str]
    edges: frozenset[str]
    snapshots: frozenset[str]
    assessments: frozenset[str]
    outside_view: int


@dataclass(frozen=True)
class Assigned:
    """What one assignment did, or would do. `assigned` counts the analyses and nodes given the engagement,
    `edges_assigned` the edges between them, `groups_assigned` the groups that file analyses,
    `snapshots_assigned` the security-signal snapshots and `assessments_assigned` the VEX assessment
    revisions; `outside_view` the records that record none and are above what the caller may read — left as
    they were, and not named."""

    engagement: str
    groups_assigned: int
    assigned: int
    edges_assigned: int
    snapshots_assigned: int
    assessments_assigned: int
    outside_view: int


@dataclass(frozen=True)
class AssignmentLocked:
    """The store is not unlocked."""


@dataclass(frozen=True)
class NotServed:
    """The engagement named is not one this server serves."""

    engagement: str


def plan_assignment(
    store: ConfidentialAssuranceStore, engagement: str, *,
    served: Collection[str], admits: Callable[[str | None], bool], security: SecurityRecords | None,
) -> AssignmentPlan | AssignmentLocked | NotServed:
    """What giving `engagement` the records with none would give — writing nothing.

    The groups that record no engagement, which carry no level and so are all within view. The analyses, nodes,
    snapshots and VEX assessments that record no engagement and that the caller may read:
    `admits` is the caller's own exposure ceiling, asked of each record's level (a record with no engagement has
    none to read it by). And the edges with none whose two ends will both be of `engagement` and are both within
    that view. What is above the caller's view is only counted: nobody assigns what they cannot see."""
    if not store.is_unlocked():
        return AssignmentLocked()
    if engagement not in served:
        return NotServed(engagement)
    unassigned = [
        (item, key)
        for items, key in ((store.list_analyses(), "analysis_id"), (store.list_nodes(), "node_id"))
        for item in items if records_no_engagement(item)
    ]
    items = frozenset(str(item[key]) for item, key in unassigned if admits(record_tlp(item)))
    groups = frozenset(str(group["group_id"]) for group in store.list_groups() if records_no_engagement(group))
    snapshots, snapshots_outside = _within_view(
        [] if security is None else security.snapshots.list_snapshots(), "snapshot_id", admits,
    )
    assessments, assessments_outside = _within_view(
        [] if security is None else security.assessments.list_unassigned_assessments(), "assessment_id", admits,
    )
    ends = items | {
        str(node["node_id"]) for node in store.list_nodes()
        if node.get("engagement") == engagement and admits(record_tlp(node))
    }
    edges = frozenset(
        str(edge["edge_id"]) for edge in store.list_edges()
        if records_no_engagement(edge) and str(edge.get("source_id")) in ends and str(edge.get("target_id")) in ends
    )
    outside = len(unassigned) - len(items) + snapshots_outside + assessments_outside
    return AssignmentPlan(engagement, groups, items, edges, snapshots, assessments, outside_view=outside)


def _within_view(
    records: Sequence[Mapping[str, object]], key: str, admits: Callable[[str | None], bool],
) -> tuple[frozenset[str], int]:
    """The ids of `records` that record no engagement and are within view, and how many such are not."""
    unassigned = [record for record in records if records_no_engagement(record)]
    within = frozenset(str(record[key]) for record in unassigned if admits(record_tlp(record)))
    return within, len(unassigned) - len(within)


def planned(plan: AssignmentPlan) -> Assigned:
    """What `plan` would do, counted as `apply_assignment` counts what it did."""
    return Assigned(
        plan.engagement, len(plan.groups), len(plan.items), len(plan.edges), len(plan.snapshots),
        len(plan.assessments), plan.outside_view,
    )


def apply_assignment(store: ConfidentialAssuranceStore, plan: AssignmentPlan) -> Assigned:
    """Give `plan.engagement` to what `plan` names: the groups, the analyses and nodes, then the edges between
    them, then the security records. A record that gained an engagement since the plan was made is left as it
    is."""

    def given(ids: frozenset[str]) -> int:
        return store.assign_unassigned(plan.engagement, only=ids) if ids else 0

    return Assigned(
        plan.engagement, given(plan.groups), given(plan.items), given(plan.edges), given(plan.snapshots),
        given(plan.assessments), plan.outside_view,
    )


def records_no_engagement(record: Mapping[str, object]) -> bool:
    """Whether `record` — a group, analysis, node, edge, snapshot or VEX assessment — is one an assignment would
    give an engagement."""
    return not record.get("engagement")
