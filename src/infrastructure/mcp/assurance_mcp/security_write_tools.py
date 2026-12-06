"""Security-signal write MCP tools.

Tools registered on arch-assurance-write:
  assurance_ingest_security_signals — submit a CycloneDX BOM (+ optional OSV
                                      advisories) as one ingest → active snapshot
  assurance_delete_security_snapshot — delete one snapshot, or every snapshot for an anchor
  assurance_record_vex_assessment   — a new revision of the VEX assessment of one finding
  assurance_reconcile_aibom         — drift report: modeled vs discovered AI-BOM

Ingestion never writes signal rows directly: the tool assembles a typed bundle and
hands it to the IngestSecuritySignals command, which owns the snapshot lifecycle
(staging → populate → complete → atomic activation) and the mutation+audit
transaction boundary. The signal-mutation capability gate is consulted first, so an
MCP ingest is denied in exactly the configurations a REST or CLI one is.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.security_signals.capability import SignalMutationDenied
from src.application.security_signals.vex import (
    RecordVexRequest,
    VexInvalid,
    VexNothingAssessed,
    VexRecorded,
    VexResult,
    record_vex_assessment,
)
from src.config.git_identity import recording_identity
from src.domain.assurance.vex_assessment import SUPPRESSING_VEX_STATUSES, VALID_VEX_STATUSES
from src.infrastructure.assurance.anchor_reader import signal_anchor
from src.infrastructure.assurance.signal_gate import current_signal_mutation_capability
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp import _refusals
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.mcp.refusal_details import FieldRejection
from src.infrastructure.mcp.tool_annotations import (
    DESTRUCTIVE_LOCAL_WRITE,
    LOCAL_WRITE,
    READ_ONLY,
)


def register_security_write_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_ingest_security_signals",
        description=(
            "Ingest security signals for one architecture anchor: submit a CycloneDX BOM "
            "document (and, optionally, the OSV advisory records for its components) as a "
            "single ingest, producing a new ACTIVE signal snapshot that supersedes the "
            "anchor's previous one. Components are classified (directness from the BOM's "
            "dependency graph); each advisory is matched to its component by package "
            "identity and version-range applicability, so not-applicable advisories are "
            "excluded and counted rather than stored as findings. "
            "bom: a parsed CycloneDX 1.x JSON document. vulnerabilities: OSV-schema records "
            "(each needs 'id' and 'affected'); omit for a BOM-only inventory snapshot. "
            "request_id: an idempotency key — resubmitting the same id with the same payload "
            "returns the original outcome and writes nothing; with a different payload it is "
            "a typed conflict. Omit it and one is generated (every call then ingests anew). "
            "Requires the assurance store unlocked with co-located signals."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
    def assurance_ingest_security_signals(
        anchor_entity_id: str,
        bom: dict[str, Any],
        vulnerabilities: list[dict[str, Any]] | None = None,
        request_id: str = "",
        source: str = "",
    ) -> dict[str, object]:
        from src.application.security_signals.capability import SignalMutationDenied  # noqa: PLC0415
        from src.infrastructure.assurance.signal_gate import (  # noqa: PLC0415
            current_signal_mutation_capability,
        )
        from src.infrastructure.assurance.signal_ingest import (  # noqa: PLC0415
            ingest_outcome_payload,
            ingest_supplied_bom,
        )

        capability = current_signal_mutation_capability(unlocked=ctx.is_available())
        if isinstance(capability, SignalMutationDenied):
            if capability.reason_code == "store_locked":
                return ctx.locked_response()
            return _refusals.signal_mutation_denied(capability.reason_code, capability.message)
        snapshot_store = ctx.snapshot_store
        if snapshot_store is None:  # unreachable once the capability allowed the write
            return ctx.locked_response()
        return ingest_outcome_payload(ingest_supplied_bom(
            anchor_entity_id,
            bom,
            records=vulnerabilities or [],
            snapshot_store=snapshot_store,
            request_id=request_id,
            source=source,
        ))

    @server.tool(
        name="assurance_delete_security_snapshot",
        description=(
            "Delete security-signal snapshots. Pass snapshot_id to delete ONE snapshot, or "
            "anchor_entity_id to delete EVERY snapshot for that anchor (the cleanup path for "
            "an anchor ingested by mistake). Deleting the ACTIVE snapshot is allowed and "
            "leaves the anchor reporting no_active_snapshot; no earlier snapshot is promoted "
            "back, so the anchor has no security posture until it is ingested again. "
            "The snapshot's components and findings go with it. Vulnerability identities, "
            "aliases, and VEX assessments are NOT deleted — they are shared or anchor-scoped "
            "and outlive any single scan. This is irreversible and audited. "
            "Requires the assurance store unlocked with co-located signals."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
    def assurance_delete_security_snapshot(
        snapshot_id: str = "",
        anchor_entity_id: str = "",
    ) -> dict[str, object]:
        from src.application.security_signals.capability import SignalMutationDenied  # noqa: PLC0415
        from src.infrastructure.assurance.anchor_reader import signal_anchor  # noqa: PLC0415
        from src.infrastructure.assurance.signal_deletion import (  # noqa: PLC0415
            delete_anchor_snapshots,
            delete_snapshot,
        )
        from src.infrastructure.assurance.signal_gate import (  # noqa: PLC0415
            current_signal_mutation_capability,
        )

        if bool(snapshot_id) == bool(anchor_entity_id):
            return _refusals.rejected_field(
                "snapshot_id", "Pass exactly one of snapshot_id or anchor_entity_id."
            )
        capability = current_signal_mutation_capability(unlocked=ctx.is_available())
        if isinstance(capability, SignalMutationDenied):
            if capability.reason_code == "store_locked":
                return ctx.locked_response()
            return _refusals.signal_mutation_denied(capability.reason_code, capability.message)
        snapshot_store = ctx.snapshot_store
        if snapshot_store is None:  # unreachable once the capability allowed the write
            return ctx.locked_response()
        if snapshot_id:
            return delete_snapshot(snapshot_id, snapshot_store=snapshot_store)
        return delete_anchor_snapshots(signal_anchor(anchor_entity_id), snapshot_store=snapshot_store)

    @server.tool(
        name="assurance_record_vex_assessment",
        description=(
            "Record what has been judged about one vulnerability finding, as a new immutable revision "
            "of its VEX assessment in the engagement addressed. Name the finding as "
            "assurance_list_vulnerabilities lists it: anchor_entity_id (its assessed_entity_id), "
            "canonical_component_id (its assessed_component_id) and canonical_vulnerability_id. "
            f"vex_status: one of {', '.join(sorted(VALID_VEX_STATUSES))}; "
            f"{' and '.join(sorted(SUPPRESSING_VEX_STATUSES))} suppress the finding and need a justification. "
            "The server records who made the judgement. A finding you do not see — of another engagement, "
            "above your clearance, or reported by no active snapshot — is answered as not found and "
            "nothing is recorded. Requires the assurance store unlocked with co-located signals."
        ),
        annotations=LOCAL_WRITE,
    )
    def assurance_record_vex_assessment(
        anchor_entity_id: str,
        canonical_component_id: str,
        canonical_vulnerability_id: str,
        vex_status: str,
        justification: str = "",
        source: str = "",
    ) -> dict[str, object]:
        capability = current_signal_mutation_capability(unlocked=ctx.is_available())
        if isinstance(capability, SignalMutationDenied):
            if capability.reason_code == "store_locked":
                return ctx.locked_response()
            return _refusals.signal_mutation_denied(capability.reason_code, capability.message)
        vex_store, snapshot_store = ctx.vex_store, ctx.snapshot_store
        if vex_store is None or snapshot_store is None:  # unreachable once the capability allowed the write
            return ctx.locked_response()
        result = run_write(lambda: record_vex_assessment(
            RecordVexRequest(
                anchor_entity_id=signal_anchor(anchor_entity_id),
                canonical_component_id=canonical_component_id,
                canonical_vulnerability_id=canonical_vulnerability_id,
                vex_status=vex_status,
                justification=justification,
                author=recording_identity(),
                source=source,
            ),
            store=vex_store, findings=snapshot_store,
        ))
        return _vex_envelope(result)

    @server.tool(
        name="assurance_reconcile_aibom",
        description=(
            "Diff a modeled AI-BOM (from the architecture model) against a discovered one "
            "(from a runtime discovery tool or an imported BOM file). "
            "Returns: added (in discovered but not modeled), removed (modeled but not discovered), "
            "and matched components. "
            "modeled_components: list of component dicts from assurance_aibom_export or manually. "
            "discovered_components: list of component dicts from an external AI discovery tool. "
            "Each component needs at least 'name'; 'purl' is used as the identity key if present."
        ),
        annotations=READ_ONLY,
    )
    def assurance_reconcile_aibom(
        modeled_components: list[dict[str, object]],
        discovered_components: list[dict[str, object]],
    ) -> dict[str, object]:
        from src.infrastructure.assurance._aibom_exporter import reconcile_aibom  # noqa: PLC0415

        return reconcile_aibom(modeled_components, discovered_components)


def _vex_envelope(result: VexResult) -> dict[str, object]:
    """The recorded revision, or the refusal REST answers with the same words."""
    match result:
        case VexRecorded(assessment_id=assessment_id, revision=revision, created_at=created_at):
            return {"assessment_id": assessment_id, "revision": revision, "created_at": created_at}
        case VexInvalid(errors=errors):
            return _refusals.rejected_fields(
                [FieldRejection(field=error.field, message=error.message) for error in errors], path="vex_assessment",
            )
        case VexNothingAssessed(message=message):
            return failure("not_found", "canonical_vulnerability_id", message)
