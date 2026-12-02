"""SignalReadToken (§6.0(f)) — pin one consistent signal snapshot across a
batch of reads.

The token covers: the availability revision (bumped by lock/unlock/
reconfigure — exposed through an inward-facing port, never the connection
manager itself), the active snapshots of the anchor (one per engagement that
assessed it, each by identity and activation), the exposure ceiling,
and the VEX revision state for the anchor. Batch reads happen under one token
and the caller revalidates before returning; ANY revision change makes the
result ``unavailable/retry`` — never partial values mixing two snapshots.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class AvailabilityState(Protocol):
    """Inward-facing availability port: a monotonic revision that changes on
    lock, unlock, and reconfiguration."""

    def availability_revision(self) -> int: ...


class SnapshotReads(Protocol):
    def list_active_snapshots(self, anchor_entity_id: str) -> list[dict[str, Any]]: ...


class SnapshotVexReads(Protocol):
    def list_anchor_assessments(self, anchor_entity_id: str) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class SignalReadToken:
    anchor_entity_id: str
    availability_revision: int
    #: (snapshot id, activated at) of each active snapshot of the anchor.
    active_snapshots: tuple[tuple[str, str], ...]
    exposure_ceiling: str | None
    vex_revision_count: int


def take_snapshot(
    anchor_entity_id: str,
    *,
    availability: AvailabilityState,
    snapshot_store: SnapshotReads,
    vex_store: SnapshotVexReads,
    exposure_ceiling: str | None,
) -> SignalReadToken:
    active = snapshot_store.list_active_snapshots(anchor_entity_id)
    return SignalReadToken(
        anchor_entity_id=anchor_entity_id,
        availability_revision=availability.availability_revision(),
        active_snapshots=tuple(
            (str(snapshot["snapshot_id"]), str(snapshot.get("activated_at") or "")) for snapshot in active
        ),
        exposure_ceiling=exposure_ceiling,
        vex_revision_count=len(vex_store.list_anchor_assessments(anchor_entity_id)),
    )


def snapshot_still_valid(
    token: SignalReadToken,
    *,
    availability: AvailabilityState,
    snapshot_store: SnapshotReads,
    vex_store: SnapshotVexReads,
    exposure_ceiling: str | None,
) -> bool:
    """Revalidation: recompute the token and require exact equality — a changed
    snapshot, ceiling, VEX state, or availability generation invalidates the batch."""
    return token == take_snapshot(
        token.anchor_entity_id,
        availability=availability,
        snapshot_store=snapshot_store,
        vex_store=vex_store,
        exposure_ceiling=exposure_ceiling,
    )

def evaluate_pinned(
    anchor_entity_id: str,
    *,
    availability: AvailabilityState,
    snapshot_store: Any,
    vex_store: Any,
    exposure_ceiling: str | None,
    evaluate: Any,
) -> tuple[Any | None, SignalReadToken]:
    """Run ``evaluate()`` under one snapshot token and revalidate before
    returning. Returns (result, token) — result is None when any covered
    revision changed mid-evaluation; the caller reports unavailable/retry,
    never partial values."""
    token = take_snapshot(
        anchor_entity_id, availability=availability, snapshot_store=snapshot_store,
        vex_store=vex_store, exposure_ceiling=exposure_ceiling,
    )
    result = evaluate()
    if not snapshot_still_valid(
        token, availability=availability, snapshot_store=snapshot_store,
        vex_store=vex_store, exposure_ceiling=exposure_ceiling,
    ):
        return None, token
    return result, token
