"""Sealing a baseline, recording, removing and re-targeting architecture references, and proposing a binding.

The tools that reach outside the assurance graph without leaving the store: a baseline pins what the
graph said at a moment, a reference names an architecture artifact — and can be removed, or moved to
the element that replaced the one it names — and `model_this` describes the architecture entity
somebody else must create. Grouped here because the one-way persistence rule is what they have in
common — none of them writes to the architecture repository, and `model_this` returns a task spec
precisely so that separation of duties survives.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.assurance import arch_reference_changes as reference_changes
from src.application.assurance import mutations as mutations
from src.application.assurance.exposure import Visible, exposure_policy_of
from src.infrastructure.assurance.architecture_basis import shared_artifact_lookup
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp import _refusals
from src.infrastructure.mcp.assurance_mcp._write_envelopes import _envelope
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.mcp.tool_annotations import (
    DESTRUCTIVE_LOCAL_WRITE,
    IDEMPOTENT_LOCAL_WRITE,
    LOCAL_WRITE,
    READ_ONLY,
)


def register_baseline_write_tools(server: MCPServer) -> None:
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_seal_baseline",
        description=(
            "Seal a signed baseline of the current assurance analysis state. "
            "The baseline captures the current audit-log head hash as a tamper-evident snapshot. "
            "Required before CAST investigations (pins the 'as-existed' model state). "
            "A sealed baseline helps keep a dated, tamper-evident record of the analysis, for example among the "
            "documentation a provider keeps under EU AI Act Art. 18."
        ),
        annotations=LOCAL_WRITE,
    )
    def assurance_seal_baseline(
        notes: str = "",
        analysis_id: str | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        # An analysis this session may not see is refused as one that does not exist (REST does the same).
        if analysis_id is not None and not isinstance(
            exposure_policy_of(ctx).apply_analysis(ctx.store.get_analysis(analysis_id)), Visible,
        ):
            return _refusals.not_found(analysis_id, path="analysis_id")
        return run_write(lambda: ctx.archive.seal_baseline(notes=notes, analysis_id=analysis_id))

    @server.tool(
        name="assurance_register_arch_ref",
        description=(
            "Record an assurance→architecture cross-reference. "
            "This is the ONLY direction allowed (one-way persistence rule). "
            "The architecture artifact ID must be a valid ID from the arch-repo-read store. "
            "Dangling refs (arch entity not found) are tolerated and marked as unresolved."
        ),
        annotations=LOCAL_WRITE,
    )
    def assurance_register_arch_ref(
        assurance_node_id: str,
        arch_artifact_id: str,
        ref_type: str,
    ) -> dict[str, object]:
        result = run_write(lambda: mutations.register_arch_ref(
            ctx.store, ctx.archive,
            assurance_node_id=assurance_node_id,
            arch_artifact_id=arch_artifact_id,
            ref_type=ref_type,
            elements=shared_artifact_lookup(),
        ))
        return _envelope(
            result, ctx, named_by={"assurance_node_id": assurance_node_id, "arch_artifact_id": arch_artifact_id},
        )

    @server.tool(
        name="assurance_remove_arch_ref",
        description=(
            "Remove one assurance→architecture cross-reference, named by the three values it was "
            "registered with. The artifact id is matched in its short or its full form. A reference "
            "the node does not hold, or a node you may not see, returns not_found. Logged in the "
            "audit trail. To move every reference from a replaced element to the element that "
            "replaced it, use assurance_retarget_arch_refs instead."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
    )
    def assurance_remove_arch_ref(
        assurance_node_id: str,
        arch_artifact_id: str,
        ref_type: str,
    ) -> dict[str, object]:
        result = run_write(lambda: reference_changes.remove_arch_ref(
            ctx.store, ctx.archive,
            assurance_node_id=assurance_node_id,
            arch_artifact_id=arch_artifact_id,
            ref_type=ref_type,
        ))
        return _envelope(
            result, ctx, named_by={"assurance_node_id": assurance_node_id, "arch_artifact_id": arch_artifact_id},
        )

    @server.tool(
        name="assurance_retarget_arch_refs",
        description=(
            "Move every assurance→architecture cross-reference you can change from one architecture "
            "element to another — for an element that was merged into another one. The element moved "
            "from need not exist any more; the element moved to must. Where a node already holds the "
            "same kind of reference to the target, its reference to the replaced element is removed "
            "and none is added (outcome already-held). dry_run (default true) returns what would move "
            "and changes nothing. visibility_limited true means a reference on a node above your "
            "clearance was left where it is."
        ),
        annotations=IDEMPOTENT_LOCAL_WRITE,
    )
    def assurance_retarget_arch_refs(
        from_arch_artifact_id: str,
        to_arch_artifact_id: str,
        dry_run: bool = True,
    ) -> dict[str, object]:
        result = run_write(lambda: reference_changes.retarget_arch_refs(
            ctx.store, ctx.archive,
            from_arch_artifact_id=from_arch_artifact_id,
            to_arch_artifact_id=to_arch_artifact_id,
            dry_run=dry_run,
            elements=shared_artifact_lookup(),
        ))
        return _envelope(result, ctx, named_by={
            "from_arch_artifact_id": from_arch_artifact_id, "to_arch_artifact_id": to_arch_artifact_id,
        })

    @server.tool(
        name="assurance_model_this",
        description=(
            "Propose an architecture entity to bind an unbound-pending control-structure-node. "
            "Returns a structured three-step task spec telling the agent what to call on "
            "arch-repo-write to create the architecture entity, then register the arch reference, "
            "then update binding_status to 'bound'. This assurance-scoped server does NOT modify "
            "the architecture repository — the GUI's create+bind path (POST /api/assurance/model-this) "
            "is the direct-bind alternative."
        ),
        annotations=READ_ONLY,
    )
    def assurance_model_this(
        assurance_node_id: str,
        suggested_arch_type: str,
        suggested_name: str,
        domain: str = "application",
    ) -> dict[str, object]:
        from src.application.assurance import model_bind as model_bind  # noqa: PLC0415

        if not ctx.is_available():
            return ctx.locked_response()
        # No architecture-write port here (separation of duties): always a task spec.
        result = run_write(lambda: model_bind.model_and_bind(
            ctx.store, ctx.archive,
            assurance_node_id=assurance_node_id,
            suggested_arch_type=suggested_arch_type,
            suggested_name=suggested_name,
            domain=domain,
            arch_creator=None,
        ))
        if isinstance(result, model_bind.BindNotFound):
            return _refusals.not_found(result.assurance_node_id, path="assurance_node_id")
        if isinstance(result, model_bind.BindLocked):
            return ctx.locked_response()
        if isinstance(result, model_bind.BindInvalid):
            # `result.error` was put on the wire verbatim, which published two words the closed
            # vocabulary never declared. The shared table names both.
            return _refusals.bind_invalid(result.error, result.message)
        if isinstance(result, model_bind.TaskRequired):
            return result.spec
        return {  # defensive: Bound never occurs with arch_creator=None
            "outcome": "bound",
            "assurance_node_id": result.assurance_node_id,
            "arch_artifact_id": result.arch_artifact_id,
        }
