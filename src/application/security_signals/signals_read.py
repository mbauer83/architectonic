"""Read the ACTIVE signal snapshots' itemized signal data, exposure-filtered.

The single application read surface behind the signal LIST tools (MCP + REST):
components of the active snapshots, and vulnerability findings (optionally scoped to one
component / purl) — always filtered by the exposure policy BEFORE returning, with a
finding only visible when its component is also visible (the same consistency rule
``compute_security_metrics`` applies). Aggregate counts read the snapshot model directly
(operational view; no per-record exposure filter, mirroring the old store stats).

**One active snapshot per element per engagement.** An element several engagements assess — one an engagement
promoted to the enterprise, which others reference — has an active snapshot in each. A list read answers the
active snapshots of every engagement the reader reads, each row carrying the ``engagement`` it was ingested in;
a reader of one engagement sees only that engagement's. An answer about one posture — the metrics — is of the
snapshot of the engagement the request addressed (`addressed_active_snapshot`).
"""

from __future__ import annotations

from typing import Any, Mapping, Protocol

from src.application.assurance.exposure import AssuranceExposurePolicy


class SnapshotReadStore(Protocol):
    """The signal-snapshot read slice the signal LIST surface needs (segregated port)."""

    def list_active_snapshots(self, anchor_entity_id: str) -> list[dict[str, Any]]: ...
    def list_snapshot_components(self, snapshot_id: str) -> list[dict[str, Any]]: ...
    def list_snapshot_findings(self, snapshot_id: str) -> list[dict[str, Any]]: ...
    def list_snapshots(self, *, anchor_entity_id: str | None = None) -> list[dict[str, Any]]: ...


class ActiveSnapshotListing(Protocol):
    """The anchor's active snapshots, one per engagement that assessed it."""

    def list_active_snapshots(self, anchor_entity_id: str) -> list[dict[str, Any]]: ...


def readable_active_snapshots(
    anchor_entity_id: str, snapshot_store: ActiveSnapshotListing, policy: AssuranceExposurePolicy,
) -> list[dict[str, Any]]:
    """The anchor's active snapshots of the engagements the reader reads; another engagement's — its components,
    findings, their number, and that there is one — are that engagement's to read."""
    return [s for s in snapshot_store.list_active_snapshots(anchor_entity_id) if policy.reads_engagement_of(s)]


def addressed_active_snapshot(
    anchor_entity_id: str, snapshot_store: ActiveSnapshotListing, policy: AssuranceExposurePolicy,
) -> dict[str, Any] | None:
    """The anchor's active snapshot of the engagement the request addressed, where the reader reads it. Work that
    addressed no engagement (the system's own) takes the one readable snapshot, where there is exactly one."""
    readable = [
        snapshot for snapshot in readable_active_snapshots(anchor_entity_id, snapshot_store, policy)
        if policy.is_addressed(snapshot)
    ]
    return readable[0] if len(readable) == 1 else None


def list_active_components(
    anchor_entity_id: str, *, snapshot_store: SnapshotReadStore, policy: AssuranceExposurePolicy,
) -> tuple[list[dict[str, Any]], int]:
    """Visible components of the anchor's active snapshots, each with its ``engagement``, + the withheld count."""
    visible: list[dict[str, Any]] = []
    withheld = 0
    for snapshot in readable_active_snapshots(anchor_entity_id, snapshot_store, policy):
        shown, hidden = policy.filter_security_records(
            snapshot_store.list_snapshot_components(str(snapshot["snapshot_id"])),
        )
        visible.extend(shown)
        withheld += hidden
    return visible, withheld


def list_active_findings(
    anchor_entity_id: str,
    *,
    snapshot_store: SnapshotReadStore,
    policy: AssuranceExposurePolicy,
    purl: str | None = None,
    component_id: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Visible findings of the anchor's active snapshots (optionally scoped to one component
    by ``component_id`` or ``purl``), each enriched with its component name/purl and carrying the
    ``engagement`` of its snapshot. A finding is withheld when its component is hidden, so the two
    stay consistent."""
    out: list[dict[str, Any]] = []
    withheld = 0
    for snapshot in readable_active_snapshots(anchor_entity_id, snapshot_store, policy):
        findings, hidden = _snapshot_findings(
            snapshot, snapshot_store=snapshot_store, policy=policy, purl=purl, component_id=component_id,
        )
        out.extend(findings)
        withheld += hidden
    return out, withheld


def _snapshot_findings(
    snapshot: Mapping[str, Any],
    *,
    snapshot_store: SnapshotReadStore,
    policy: AssuranceExposurePolicy,
    purl: str | None,
    component_id: str | None,
) -> tuple[list[dict[str, Any]], int]:
    """The visible findings of one active snapshot, as `list_active_findings` answers them."""
    snapshot_id = str(snapshot["snapshot_id"])
    # The anchor **as stored**, not as asked for. The store canonicalises an entity id to
    # `PREFIX@epoch.random`, so a caller passing the full slugged form used to get it echoed back
    # while `list_all_active_findings` — which passes the stored ids it just read — reported the
    # canonical one. One field, two values, depending on which read you called: joining the two
    # result sets on `assessed_entity_id` matched nothing.
    assessed_entity_id = str(snapshot["anchor_entity_id"])
    visible_components, _ = policy.filter_security_records(snapshot_store.list_snapshot_components(snapshot_id))
    component_by_id = {str(c["component_id"]): c for c in visible_components}
    visible_findings, withheld = policy.filter_security_records(snapshot_store.list_snapshot_findings(snapshot_id))
    out: list[dict[str, Any]] = []
    for finding in visible_findings:
        cid = str(finding["component_id"])
        component = component_by_id.get(cid)
        if component is None:
            withheld += 1  # its component is hidden → the finding is hidden with it
            continue
        if component_id is not None and cid != component_id:
            continue
        if purl is not None and str(component.get("purl") or "") != purl:
            continue
        out.append({
            **dict(finding),
            "assessed_entity_id": assessed_entity_id,
            "component_name": component.get("name"),
            "component_purl": component.get("purl"),
            "component_directness": component.get("directness"),
        })
    return out, withheld


def _active_assessed_entity_ids(snapshot_store: SnapshotReadStore, policy: AssuranceExposurePolicy) -> list[str]:
    """The architecture entities with an active security-signal snapshot of an engagement the reader reads (the
    assessed entities), sorted for deterministic output."""
    readable = _readable_snapshots(snapshot_store, policy)
    return sorted({str(r["anchor_entity_id"]) for r in readable if str(r["status"]) == "active"})


def _readable_snapshots(snapshot_store: SnapshotReadStore, policy: AssuranceExposurePolicy) -> list[dict[str, Any]]:
    """Every snapshot of an engagement the reader reads."""
    return [snapshot for snapshot in snapshot_store.list_snapshots() if policy.reads_engagement_of(snapshot)]


def list_all_active_findings(
    *,
    snapshot_store: SnapshotReadStore,
    policy: AssuranceExposurePolicy,
    purl: str | None = None,
    component_id: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Visible findings across the active snapshots of ALL assessed entities (each finding
    tagged with its ``assessed_entity_id``). The cross-entity view behind the no-anchor
    ``assurance_list_vulnerabilities`` call. Exposure-filtered per entity, same as the
    single-entity path."""
    out: list[dict[str, Any]] = []
    withheld = 0
    for entity_id in _active_assessed_entity_ids(snapshot_store, policy):
        findings, w = list_active_findings(
            entity_id, snapshot_store=snapshot_store, policy=policy, purl=purl, component_id=component_id,
        )
        out.extend(findings)
        withheld += w
    return out, withheld


def signals_stats(*, snapshot_store: SnapshotReadStore, policy: AssuranceExposurePolicy) -> dict[str, Any]:
    """Operational aggregate over the signal snapshots of the engagements the reader reads (not filtered by
    classification — the tool is unlock-gated — but another engagement's snapshots are not counted). Counts
    snapshots and the SBOM components / findings of the active snapshots, and enumerates the ASSESSED
    ENTITIES (the architecture entities that have an active security-signal snapshot) so callers need no
    out-of-band lookup to learn which entities carry signals. ``bom_component_count`` names the SBOM package
    count explicitly, to keep it distinct from the architecture *component* the snapshot is attached to."""
    snapshots = _readable_snapshots(snapshot_store, policy)
    active = [r for r in snapshots if str(r["status"]) == "active"]
    assessed_entities: list[dict[str, Any]] = []
    components = 0
    findings = 0
    for snapshot in active:
        snapshot_id = str(snapshot["snapshot_id"])
        bom_component_count = len(snapshot_store.list_snapshot_components(snapshot_id))
        finding_count = len(snapshot_store.list_snapshot_findings(snapshot_id))
        components += bom_component_count
        findings += finding_count
        assessed_entities.append({
            "entity_id": str(snapshot["anchor_entity_id"]),
            "engagement": snapshot.get("engagement"),
            "snapshot_id": snapshot_id,
            "bom_component_count": bom_component_count,
            "finding_count": finding_count,
        })
    assessed_entities.sort(key=lambda r: (r["entity_id"], str(r["engagement"] or "")))
    return {
        "total_snapshots": len(snapshots),
        "active_snapshots": len(active),
        "assessed_entity_count": len({r["entity_id"] for r in assessed_entities}),
        "assessed_entities": assessed_entities,
        "active_snapshot_bom_components": components,
        "active_snapshot_findings": findings,
    }
