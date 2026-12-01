"""Assurance read-only MCP tools (core).

Tools registered on arch-assurance-read:
  assurance_store_status  — store config/lock status (gating check; always callable)
  assurance_list_nodes    — list assurance entities with filters
  assurance_read_node     — read a single assurance entity (+ factor report for a failure mode)
  assurance_fmea_matrix   — the failure-mode matrix (registered in fmea_read_tools.py)
  assurance_list_edges    — list connections in/out of a node
  assurance_stats         — counts by type
  assurance_verify        — run the structural validity rules
  assurance_guidance      — per-step STPA/CAST/GRC method guidance
  assurance_stpa_complete — STPA coverage profile check
  assurance_cast_complete — CAST coverage profile check
  assurance_grc_complete  — GRC control-coverage-complete check

Dashboard/case tools are in dashboard_tools.py (registered via register_dashboard_tools).
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.access.acting import acting_principal
from src.application.assurance.analysis_listing import AnalysisFilter, list_visible_analyses
from src.application.assurance.exposure import exposure_policy_of
from src.application.assurance.reader_reach import is_cleared
from src.application.response_shaping import project_page, records_page
from src.application.verification.completeness_page import completeness_page
from src.domain.identity.principal import LOCAL_USER
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, PageRequest
from src.infrastructure.assurance.architecture_basis import current_architecture_basis
from src.infrastructure.mcp.assurance_mcp.context import (
    ANALYSIS_SCOPE_HINT,
    get_assurance_context,
)
from src.infrastructure.mcp.assurance_mcp.dashboard_tools import register_dashboard_tools
from src.infrastructure.mcp.assurance_mcp.fmea_read_tools import register_fmea_read_tools
from src.infrastructure.mcp.assurance_mcp.node_list_tools import register_node_list_tools
from src.infrastructure.mcp.assurance_mcp.security_read_tools import register_security_read_tools
from src.infrastructure.mcp.read_tool_responses import FIELDS_HINT, PAGE_HINT, page_size
from src.infrastructure.mcp.tool_annotations import READ_ONLY

#: Said the same way on all three completeness profiles, because it is the same decision. The
#: application layer has taken `analysis_id` throughout; only the tool surface was dropping it, so an
#: agent could ask "is this analysis complete?" of the store and never of the analysis.
_SCOPED_TO_ONE_ANALYSIS = (
    " Pass `analysis_id` to check one analysis rather than the whole store: a completeness profile is"
    " defined per unit of work, so a store holding several answers with gaps belonging to none of"
    " them. checks gives every check's verdict and gap_count; items is one page of the gaps, one row"
    " per (check, node). " + PAGE_HINT + FIELDS_HINT
)

FAILURE_MODE_NODE_TYPE = "failure-mode"


def register_read_tools(server: MCPServer) -> None:
    register_security_read_tools(server)
    register_dashboard_tools(server)
    register_fmea_read_tools(server)
    register_node_list_tools(server)
    ctx = get_assurance_context()

    @server.tool(
        name="assurance_store_status",
        description=(
            "Return the current status of the confidential assurance store: whether it is "
            "configured, locked, or unlocked, and whether the caller is cleared to read it. Always callable — "
            "does not require the store to be open or the caller to be cleared."
        ),
        annotations=READ_ONLY,
    )
    def assurance_store_status() -> dict[str, object]:
        from src.infrastructure.mcp.assurance_mcp.context import default_db_path  # noqa: PLC0415

        bundle = ctx._bundle()  # noqa: SLF001
        store = bundle.store
        unlocked = store.is_unlocked()
        db_path = default_db_path()
        cleared = is_cleared()
        return {
            "store_backend": bundle.store_backend,
            "signals_backend": bundle.signals_backend,
            "max_classification": ctx.max_classification,
            "db_path": store_location_for_caller(db_path),
            "cleared": cleared,
            "db_exists": db_path.exists(),
            "unlocked": unlocked,
            "status": "unlocked" if unlocked else ("locked" if db_path.exists() else "not_initialised"),
            "hint": (
                None
                if unlocked
                else (
                    "Run `arch-assurance unlock` to open the store."
                    if db_path.exists()
                    else "Run `arch-assurance init` to initialise the store."
                )
            ),
        }

    @server.tool(
        name="assurance_read_node",
        description=(
            "Read a single assurance entity by node_id. Returns all attributes and content. "
            "For a failure-mode it also returns factor_report, the same answer as "
            "assurance_fmea_factors: each factor's effective value, whether it is derived or "
            "asserted, and the basis_digest that a judgement must be recorded against — pass that "
            "digest to assurance_set_fmea_factor, which is the only way an assertion applies. Plus "
            "the action priority, whether an occurrence is being asked for at all, the single next "
            "action that would advance the row, and its placement in the matrix."
        ),
        annotations=READ_ONLY,
    )
    def assurance_read_node(node_id: str) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        policy = exposure_policy_of(ctx)
        node = ctx.store.get_node(node_id)
        from src.application.assurance.exposure import Visible  # noqa: PLC0415
        outcome = policy.apply_node(node)
        if not isinstance(outcome, Visible):
            return ctx.not_found_response(node_id)
        edges_out = ctx.store.list_edges(source_id=node_id)
        edges_in = ctx.store.list_edges(target_id=node_id)
        payload: dict[str, object] = {
            "node": outcome.value,
            "outgoing_edges": edges_out,
            "incoming_edges": edges_in,
        }
        # A failure mode's factors are its content, and the digest is only obtainable here: an
        # agent working through MCP has no other read of the matrix, so without this the write
        # tool cannot be used at all.
        if str(dict(outcome.value).get("node_type") or "") == FAILURE_MODE_NODE_TYPE:
            from src.application.assurance.fmea_failure_mode_read import (  # noqa: PLC0415
                FailureModeFactors,
                failure_mode_factors,
            )
            from src.infrastructure.assurance.architecture_basis import (  # noqa: PLC0415
                current_architecture_basis,
            )

            report = failure_mode_factors(
                node_id, store=ctx.store, policy=policy, read_basis=current_architecture_basis,
            )
            payload["factor_report"] = (
                report.payload() if isinstance(report, FailureModeFactors) else None
            )
        return payload

    @server.tool(
        name="assurance_stats",
        description=("Return counts of assurance nodes and edges by type." + ANALYSIS_SCOPE_HINT),
        annotations=READ_ONLY,
    )
    def assurance_stats(analysis_id: str | None = None) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        policy = exposure_policy_of(ctx)
        nodes, edges = ctx.exposed_graph(analysis_id=analysis_id)
        # `redact_stats` narrows the edges it is given to the visible node set itself. Handing it the
        # already-narrowed set is not a double filter with a second meaning: it is the same filter
        # against the same node ids, so it is a no-op — and it saves a second `list_edges()`.
        return policy.redact_stats(nodes, edges)

    @server.tool(
        name="assurance_verify",
        description=(
            "Run the hard structural validity checks on all assurance entities in the store you may "
            "see. valid and the error/warning/info counts describe every finding; items is one page "
            "of them, errors first. Each finding names its sentence by message_key, and messages "
            "states each key's sentence once. "
            f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); next_cursor, when not "
            "null, is passed back as cursor for the next page. " + FIELDS_HINT +
            "Also emits W501 modeling-gap findings for unbound-pending control-structure-nodes."
        ),
        annotations=READ_ONLY,
    )
    def assurance_verify(
        limit: int | None = None, cursor: str | None = None, fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.assurance_verification_page import (  # noqa: PLC0415
            verification_page,
            visible_verification,
        )
        from src.infrastructure.assurance.arch_ref_resolver import dangling_arch_refs  # noqa: PLC0415
        from src.infrastructure.assurance.architecture_basis import shared_artifact_lookup  # noqa: PLC0415
        from src.infrastructure.assurance.reference_vocab import provisions_by_source  # noqa: PLC0415

        result = visible_verification(
            ctx.store, exposure_policy_of(ctx),
            basis=current_architecture_basis(), provisions=provisions_by_source(),
        )
        payload = verification_page(
            result, PageRequest(limit=page_size("assurance_verify", limit), cursor=cursor),
        )
        # An assurance node citing an architecture artifact that no longer exists is a
        # modelling gap, and this is the read that surfaces gaps. Reported separately from
        # the store's own findings because it is a statement about the *pair* of models,
        # and it is informational: the architecture is allowed to move on.
        lookup = shared_artifact_lookup()
        if lookup is not None:
            payload["architecture_references"] = dangling_arch_refs(ctx.store, lookup)
        return project_page(payload, fields)

    @server.tool(
        name="assurance_stpa_complete",
        description=(
            "Run the stpa-basic-complete coverage profile check on the assurance store. "
            "Checks: every hazard has ≥1 leads-to loss; every UCA has ≥1 concerns control-action "
            "AND ≥1 leads-to hazard; every loss-scenario explains ≥1 UCA or ≥1 hazard; every UCA and "
            "loss-scenario has ≥1 derives constraint. Returns gap counts and node IDs for each check."
            + _SCOPED_TO_ONE_ANALYSIS
        ),
        annotations=READ_ONLY,
    )
    def assurance_stpa_complete(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.stpa_complete import run_stpa_complete  # noqa: PLC0415

        return project_page(completeness_page(
            run_stpa_complete(ctx.store, analysis_id=analysis_id),
            PageRequest(limit=page_size("assurance_stpa_complete", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_guidance",
        description=(
            "Return per-step STPA/CAST/GRC method guidance: what the step means, why it matters, "
            "and which standard applies. Always callable — does not require the store to be open. "
            "Topic examples: 'stpa-losses', 'stpa-hazards', 'stpa-control-structure', "
            "'stpa-ucas', 'stpa-constraints', 'stpa-loss-scenarios', 'grc-risk', 'grc-obligations', "
            "'cast-investigation'. An unknown topic answers with the full list of available topics."
        ),
        annotations=READ_ONLY,
    )
    def assurance_guidance(topic: str) -> dict[str, object]:
        from src.application.assurance.guidance import lookup  # noqa: PLC0415

        return lookup(topic)

    @server.tool(
        name="assurance_cast_complete",
        description=(
            "Run the cast-complete coverage profile check. "
            "Fails if any incident exists without a sealed analysis_baseline. "
            "Also checks: every incident has ≥1 investigates edge; every corrective-action "
            "has ≥1 derives edge to a constraint. Returns gap counts per check."
            + _SCOPED_TO_ONE_ANALYSIS
        ),
        annotations=READ_ONLY,
    )
    def assurance_cast_complete(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.cast_complete import run_cast_complete  # noqa: PLC0415

        return project_page(completeness_page(
            run_cast_complete(ctx.store, ctx.archive, analysis_id=analysis_id),
            PageRequest(limit=page_size("assurance_cast_complete", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_grc_complete",
        description=(
            "Run the grc-control-coverage-complete profile check. "
            "Checks: every obligation has ≥1 complies-with constraint; "
            "every risk has a treatment attribute; every risk has an accountable-for owner. "
            "Returns gap counts per check."
            + _SCOPED_TO_ONE_ANALYSIS
        ),
        annotations=READ_ONLY,
    )
    def assurance_grc_complete(
        analysis_id: str | None = None, limit: int | None = None, cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        from src.application.verification.grc_complete import run_grc_complete  # noqa: PLC0415

        return project_page(completeness_page(
            run_grc_complete(ctx.store, analysis_id=analysis_id),
            PageRequest(limit=page_size("assurance_grc_complete", limit), cursor=cursor),
        ), fields)

    @server.tool(
        name="assurance_list_analyses",
        description=(
            "List assurance analyses — the aggregate roots for units of STPA/CAST/GRC work. "
            "Filter by method (STPA/CAST/GRC) or status; unassigned=true keeps only analyses that record no "
            "engagement. Pass analysis_id to fetch one analysis. "
            "Above-ceiling analyses are omitted; an absent or above-ceiling id returns not_found. "
            "The list is one page of analyses, by id. " + PAGE_HINT + FIELDS_HINT
        ),
        annotations=READ_ONLY,
    )
    def assurance_list_analyses(
        method: str | None = None,
        status: str | None = None,
        analysis_id: str | None = None,
        unassigned: bool = False,
        limit: int | None = None,
        cursor: str | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, object]:
        if not ctx.is_available():
            return ctx.locked_response()
        policy = exposure_policy_of(ctx)
        if analysis_id:
            from src.application.assurance.exposure import Visible  # noqa: PLC0415

            outcome = policy.apply_analysis(ctx.store.get_analysis(analysis_id))
            if isinstance(outcome, Visible):
                return {"analysis": outcome.value}
            return ctx.not_found_response(analysis_id)
        exposed, _ = list_visible_analyses(
            ctx.store, policy, AnalysisFilter(method=method, status=status, unassigned=unassigned),
        )
        return project_page(records_page(
            exposed, PageRequest(limit=page_size("assurance_list_analyses", limit), cursor=cursor),
            by=("analysis_id",),
        ), fields)


def store_location_for_caller(db_path: Path) -> str | None:
    """Where the store is on disk, told only to the single local user of a backend without accounts.

    Row 9.1: a non-administrator sees no absolute path. Over MCP a caller never administers the
    deployment (a token cannot carry `administer`), so under accounts nobody is told; clearance to read
    the store's content is not a reason to know where its file lives.
    """
    return str(db_path) if acting_principal() == LOCAL_USER else None
