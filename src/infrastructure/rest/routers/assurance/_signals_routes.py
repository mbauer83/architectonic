"""Security-signal reads over active snapshots and BOM ingestion.

Reads are unlock-gated and exposure-filtered before aggregation.
The route manifest applies ``Cache-Control: no-store`` across the assurance surface.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Query, status

from src.application.response_contract import Detail
from src.application.response_shaping import records_page
from src.application.security_signals.metrics import compute_security_metrics
from src.application.security_signals.read_token import AvailabilityState, evaluate_pinned
from src.application.security_signals.vex_reads import assessed_findings_page
from src.infrastructure.assurance.anchor_reader import signal_anchor
from src.infrastructure.rest.contracts.assurance_signals import (
    SecurityComponentListResponse,
    SecurityComponentResponse,
    SecurityFindingListResponse,
    SecurityMetricsResponse,
    SecuritySignalStatsResponse,
    SignalAnchorTypeListResponse,
    SignalIngestResponse,
    VulnerabilityImpactResponse,
)
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    ErrorCode,
    FieldError,
    ValidationErrorDetails,
)
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_SECURITY
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.assurance._http import not_found as _not_found
from src.infrastructure.rest.routers.assurance._signal_access import mutating_context, readable_context
from src.infrastructure.rest.routers.assurance._vex_routes import vex_router

signals_router = APIRouter(tags=[TAG_ASSURANCE_SECURITY])
signals_router.include_router(vex_router)

_NO_SIGNALS_STORE = "no co-located signals store"

# Every route here declares ``response_model_exclude_unset``. The DTOs enumerate which keys an
# outcome *may* carry — the outcome itself is named by ``status`` or ``availability`` — and the
# response is exactly the keys the projection produced. Not ``exclude_none``: a key the projection
# emits as null is part of its answer, and the REST and MCP surfaces are required to return the
# same body for the same command.


@signals_router.get("/api/assurance/arch-artifacts/{arch_artifact_id}/security-metrics",
    summary="Security posture for one anchor", response_model=SecurityMetricsResponse,
    response_model_exclude_unset=True)
def security_metrics(arch_artifact_id: str) -> dict[str, Any]:
    ctx, pol = readable_context()
    anchor = signal_anchor(arch_artifact_id)
    snapshot_store = ctx.snapshot_store
    vex_store = ctx.vex_store
    if snapshot_store is None or vex_store is None:
        return {
            "availability": "unavailable",
            "reason": "metrics require the SQLCipher store with co-located signals",
        }
    if not isinstance(ctx.store, AvailabilityState):
        metrics = compute_security_metrics(
            anchor, snapshot_store=snapshot_store, vex_store=vex_store, policy=pol,
        )
        return asdict(metrics)
    # Snapshot pinning: the whole read batch happens under one token; any
    # activation / lock cycle / ceiling / VEX change mid-evaluation yields
    # unavailable/retry — never values mixing two snapshots.
    result, _token = evaluate_pinned(
        anchor,
        availability=ctx.store,
        snapshot_store=snapshot_store,
        vex_store=vex_store,
        exposure_ceiling=pol.ceiling,
        evaluate=lambda: compute_security_metrics(
            anchor, snapshot_store=snapshot_store, vex_store=vex_store, policy=pol,
        ),
    )
    if result is None:
        return {"availability": "unavailable", "reason": "snapshot changed mid-evaluation; retry"}
    return asdict(result)


@signals_router.get("/api/assurance/arch-artifacts/{arch_artifact_id}/security-components",
    summary="Components of an anchor's active snapshot",
    response_model=SecurityComponentListResponse,
    response_model_exclude_unset=True)
def security_components(arch_artifact_id: str, page: PageQuery) -> dict[str, Any]:
    """Components of the anchor's active signal snapshot (exposure-filtered)."""
    from src.application.security_signals.signals_read import list_active_components  # noqa: PLC0415

    ctx, pol = readable_context()
    snapshot_store = ctx.snapshot_store
    if snapshot_store is None:
        return {**records_page([], page, by=("component_id",)), "reason": _NO_SIGNALS_STORE}
    components = list_active_components(signal_anchor(arch_artifact_id), snapshot_store=snapshot_store, policy=pol)
    return {
        **records_page(components, page, by=("component_id",)),
        "visibility_limited": pol.scope().visibility_limited,
    }


@signals_router.get("/api/assurance/security-components/{component_id}",
    summary="One security component by its internal id", response_model=SecurityComponentResponse)
def security_component(component_id: str) -> dict[str, Any]:
    """One component, addressed by the ``SCM@…`` id this system minted for it.

    Not by its PURL. A PURL identifies a *package* in a vocabulary another standard owns, its
    grammar carries `/`, `?` and `#` deliberately, and the same package arrives under different
    references from different feeds — so it filters the collection
    (``…/security-components?purl=``) and it is stored on the row, but it does not address the
    resource. See ADR *Resource Addressing: Identity in the Path, Filters in the Query*.

    Above-ceiling components answer 404, identically to absent ones: a distinguishable refusal
    would disclose that the component exists.
    """
    ctx, pol = readable_context()
    snapshot_store = ctx.snapshot_store
    if snapshot_store is None:
        raise _not_found(_NO_SIGNALS_STORE)
    row = snapshot_store.get_component(component_id)
    if row is None:
        raise _not_found(f"no security component {component_id!r}")
    visible = pol.filter_security_records([row]).visible
    if not visible:
        raise _not_found(f"no security component {component_id!r}")
    return {"component": visible[0]}


@signals_router.get("/api/assurance/arch-artifacts/{arch_artifact_id}/security-findings",
    summary="Findings of an anchor's active snapshot", response_model=SecurityFindingListResponse,
    response_model_exclude_unset=True)
def security_findings(
    arch_artifact_id: str, page: PageQuery, purl: str | None = None, component_id: str | None = None,
    detail: Detail = Query("summary", description=(
        "summary: each finding with its current VEX assessment; full: and every revision of it.")),
) -> dict[str, Any]:
    """Vulnerability findings of the anchor's active snapshot, optionally scoped to one
    component by purl or component_id (the component-details view), each with its current VEX
    assessment in its engagement (`vex_assessment`), and under ``detail=full`` every revision
    (`vex_revisions`). Exposure-filtered."""
    from src.application.security_signals.signals_read import list_active_findings  # noqa: PLC0415

    ctx, pol = readable_context()
    snapshot_store = ctx.snapshot_store
    if snapshot_store is None:
        return {**records_page([], page, by=("finding_id",)), "reason": _NO_SIGNALS_STORE}
    findings = list_active_findings(
        signal_anchor(arch_artifact_id), snapshot_store=snapshot_store, policy=pol,
        purl=purl, component_id=component_id)
    return {
        **assessed_findings_page(findings, page, detail, store=ctx.vex_store, policy=pol),
        "visibility_limited": pol.scope().visibility_limited,
    }


@signals_router.get("/api/assurance/security-stats", summary="Signal-snapshot aggregates",
    response_model=SecuritySignalStatsResponse,
    response_model_exclude_unset=True)
def security_stats() -> dict[str, Any]:
    """Signal-snapshot aggregate counts (snapshots + active-snapshot components/findings)."""
    from src.application.security_signals.signals_read import signals_stats  # noqa: PLC0415

    ctx, pol = readable_context()
    snapshot_store = ctx.snapshot_store
    if snapshot_store is None:
        return {"reason": _NO_SIGNALS_STORE}
    return dict(signals_stats(snapshot_store=snapshot_store, policy=pol))


class IngestSignalsBody(Stated):
    bom: dict[str, Any]
    vulnerabilities: list[dict[str, Any]] = []
    request_id: str = ""
    source: str = ""


@signals_router.post("/api/assurance/arch-artifacts/{arch_artifact_id}/security-snapshots",
    summary="Ingest a BOM as a new snapshot", response_model=SignalIngestResponse,
    response_model_exclude_unset=True)
def ingest_security_signals(arch_artifact_id: str, body: IngestSignalsBody) -> dict[str, Any]:
    """Ingest a supplied CycloneDX BOM (+ optional OSV advisories) for one anchor,
    producing a new active signal snapshot. Same capability gate, same command, and
    same outcome projection as the MCP tool.

    The anchor is the path; ``status`` in the body reports which outcome occurred. The status code
    stays the projection's own — a replay is not a fresh activation, and the two are distinguished
    by both.
    """
    from src.infrastructure.assurance.signal_ingest import (  # noqa: PLC0415
        ingest_outcome_payload,
        ingest_supplied_bom,
    )

    ctx = mutating_context()
    assert ctx.snapshot_store is not None  # noqa: S101 — established by the capability gate
    payload = dict(ingest_outcome_payload(ingest_supplied_bom(
        arch_artifact_id,
        body.bom,
        records=body.vulnerabilities,
        snapshot_store=ctx.snapshot_store,
        request_id=body.request_id,
        source=body.source,
    )))
    _reject_failed_ingest(payload)
    return payload


def _reject_failed_ingest(payload: dict[str, Any]) -> None:
    """Turn a non-success ingest outcome into the shared envelope, keeping its status.

    The projection already decides which outcomes are failures and with what status; that decision
    stays where it is, and only the *shape* changes — an unsuccessful ingest is an error body, not a
    success body carrying a status word a caller has to know to read.
    """
    from src.infrastructure.assurance.signal_ingest import INGEST_STATUS_CODES  # noqa: PLC0415

    outcome = str(payload.get("status"))
    status_code = INGEST_STATUS_CODES[outcome]
    if status_code < 400:
        return
    if outcome == "invalid":
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "the submitted BOM was rejected",
            ValidationErrorDetails(
                field_errors=[
                    FieldError(field=str(e["field"]), message=str(e["message"]))
                    for e in payload.get("errors", [])
                ]
            ),
        )
    message = str(payload.get("message") or payload.get("reason") or f"ingest {outcome}")
    code: ErrorCode = "conflict" if status_code == status.HTTP_409_CONFLICT else "internal_error"
    raise ApiError(status_code, code, message)


@signals_router.get("/api/assurance/vulnerabilities/{identifier}/impact",
    summary="Entities affected by one vulnerability", response_model=VulnerabilityImpactResponse,
    response_model_exclude_unset=True)
def vulnerability_impact(identifier: str) -> dict[str, Any]:
    """Every entity currently affected by one vulnerability, by any of its ids.

    The reverse of the anchor-keyed reads: resolves the identifier through the
    canonical identity that merges CVE/GHSA/PYSEC aliases, so the answer does not
    depend on which feed's id the caller happens to hold.
    """
    from src.infrastructure.assurance.signal_impact import find_vulnerability_impact  # noqa: PLC0415

    ctx, pol = readable_context()
    snapshot_store = ctx.snapshot_store
    vex_store = ctx.vex_store
    if snapshot_store is None or vex_store is None:
        return {"found": False, "affected": [], "reason": _NO_SIGNALS_STORE}
    payload = dict(find_vulnerability_impact(
        identifier, impact_store=snapshot_store, vex_store=vex_store, policy=pol))
    if not payload.get("found"):
        notes = "; ".join(str(note) for note in payload.get("notes", []))
        raise _not_found(notes or f"no active snapshot mentions {identifier!r}")
    return payload


@signals_router.get("/api/assurance/signal-anchor-types", summary="Admissible anchor types",
    response_model=SignalAnchorTypeListResponse)
def signal_anchor_types() -> dict[str, Any]:
    """Admissible ArchiMate anchor types for a signal snapshot.

    A single backend source of truth: clients consume this rather than redeclaring
    the list, so a GUI that offers ingest and an API that accepts it cannot drift
    apart. Un-gated — it is a static vocabulary, not store content.
    """
    from src.domain.assurance.security_signal_snapshot import ADMISSIBLE_ANCHOR_TYPES  # noqa: PLC0415

    return {"anchor_types": list(ADMISSIBLE_ANCHOR_TYPES)}
