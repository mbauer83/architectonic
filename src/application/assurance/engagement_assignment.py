"""Giving the assurance items no engagement was recorded for to one engagement (7.5).

Items made before analyses, nodes and edges recorded their engagement have none. Where one engagement is
served they count as its; otherwise they are read only by a principal who reads every engagement served,
until a system administrator gives them to one here. Only items with no engagement are changed: an item's
recorded engagement is never moved.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from src.application.assurance.ports import ConfidentialAssuranceStore


@dataclass(frozen=True)
class Assigned:
    engagement: str
    assigned: int


@dataclass(frozen=True)
class AssignmentLocked:
    """The store is not unlocked."""


@dataclass(frozen=True)
class NotServed:
    """The engagement named is not one this server serves."""

    engagement: str


def assign_unassigned(
    store: ConfidentialAssuranceStore, engagement: str, *, served: Collection[str],
) -> Assigned | AssignmentLocked | NotServed:
    if not store.is_unlocked():
        return AssignmentLocked()
    if engagement not in served:
        return NotServed(engagement)
    return Assigned(engagement, store.assign_unassigned(engagement))


def records_no_engagement(record: Mapping[str, object]) -> bool:
    """Whether `record` — an analysis, node or edge — is one `assign_unassigned` would give an engagement."""
    return not record.get("engagement")
