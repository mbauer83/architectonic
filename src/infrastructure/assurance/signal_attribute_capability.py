"""Configured SignalAttributeCapability: viewpoint attribute values from the
D9 metrics use case, snapshot-pinned per anchor.

Injected at composition time in assurance-enabled deployments (the null
capability serves the rest) — availability is evaluated per CALL, never at
wiring time, so lock-state changes at runtime behave correctly. Each batch
pins one snapshot token per anchor and revalidates every token after all
reads; any change makes the whole batch unavailable — values from different
snapshots are never mixed. An anchor with no active snapshot contributes NO values
(absent ⇒ default styling), never a fabricated zero."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict

from src.application.assurance.exposure import exposure_policy_of
from src.application.security_signals.metrics import compute_security_metrics
from src.application.security_signals.read_token import (
    AvailabilityState,
    SignalReadToken,
    snapshot_still_valid,
    take_snapshot,
)
from src.application.viewpoints.ports import (
    NullSignalAttributeCapability,
    SignalAttributeCapability,
    SignalBasisSnapshot,
    SignalMetricsBatch,
)
from src.domain.assurance.classification import most_sensitive
from src.infrastructure.assurance.anchor_reader import signal_anchor
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext, get_assurance_context


class AssuranceSignalAttributeCapability:
    def __init__(self, context_lookup: Callable[[], AssuranceContext] = get_assurance_context) -> None:
        self._context_lookup = context_lookup

    def fetch_metrics(
        self, entity_ids: Sequence[str], metric_names: Sequence[str],
    ) -> SignalMetricsBatch:
        ctx = self._context_lookup()
        policy = exposure_policy_of(ctx)
        if policy.check_locked():
            return SignalMetricsBatch(available=False, note="assurance store locked")
        snapshot_store = ctx.snapshot_store
        vex_store = ctx.vex_store
        if snapshot_store is None or vex_store is None:
            return SignalMetricsBatch(
                available=False,
                note="signal metrics require the SQLCipher store with co-located signals",
            )
        store = ctx.store
        if not isinstance(store, AvailabilityState):
            return SignalMetricsBatch(available=False, note="store exposes no availability state")

        tokens: dict[str, SignalReadToken] = {}
        values: dict[tuple[str, str], object] = {}
        basis_snapshots: list[SignalBasisSnapshot] = []
        classifications: list[str] = []
        for entity_id in entity_ids:
            # A diagram may draw a promoted element by its proxy: its values are the element's, keyed as drawn.
            anchor = signal_anchor(entity_id)
            token = take_snapshot(
                anchor, availability=store, snapshot_store=snapshot_store,
                vex_store=vex_store, exposure_ceiling=policy.ceiling,
            )
            tokens[entity_id] = token
            metrics = compute_security_metrics(
                anchor, snapshot_store=snapshot_store, vex_store=vex_store, policy=policy,
            )
            if metrics.basis_snapshot_id is None:
                continue  # no active snapshot of this engagement: absent values, never fabricated zeros
            basis_snapshots.append(SignalBasisSnapshot(
                anchor_entity_id=anchor,
                snapshot_id=metrics.basis_snapshot_id,
                activated_at=metrics.basis_activated_at or "",
            ))
            if metrics.computed_classification:
                classifications.append(metrics.computed_classification)
            payload = asdict(metrics)
            for metric_name in metric_names:
                value = payload.get(metric_name)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    values[(entity_id, metric_name)] = value
        for entity_id, token in tokens.items():
            if not snapshot_still_valid(
                token, availability=store, snapshot_store=snapshot_store,
                vex_store=vex_store, exposure_ceiling=policy.ceiling,
            ):
                return SignalMetricsBatch(
                    available=False, note="signal snapshot changed mid-evaluation; retry",
                )
        classification = most_sensitive(classifications)
        return SignalMetricsBatch(
            available=True, values=values,
            classification=classification, basis_snapshots=tuple(basis_snapshots),
        )

def composed_signal_attribute_capability() -> "SignalAttributeCapability":
    """Composition-root selection: CONFIGURED capability when the assurance
    capability is present in this deployment, otherwise the null capability.
    The decision is configuration-shaped (store file + key reachable), never
    the current lock state — availability is evaluated per call instead."""
    from src.infrastructure.assurance.capability import capability_for_deployment  # noqa: PLC0415

    if capability_for_deployment().enabled:
        return AssuranceSignalAttributeCapability()
    return NullSignalAttributeCapability()
