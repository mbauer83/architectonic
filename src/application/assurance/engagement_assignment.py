"""Giving the assurance items no engagement was recorded for to one engagement (7.5).

Items made before analyses, nodes and edges recorded their engagement have none. While exactly one engagement
is served, the store gives them that engagement when it opens — written, once and for good, so attaching a
second engagement later leaves them where they were (`sole_engagement`, applied by each store's upgrade on
open, and before a second engagement is attached). Where several are served nothing is written: such items
are read only by a principal who reads every engagement served, until a system administrator gives them to
one here. Only items with no engagement are changed: an item's recorded engagement is never moved.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from src.application.assurance.ports import ConfidentialAssuranceStore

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
