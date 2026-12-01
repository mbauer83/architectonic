"""Policy actions for MCP-only operations."""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation, named_tool

OPERATIONS = (
    named_tool("artifact_query_list_artifacts", "read", r.rows(selection="repo_scope")),
    named_tool(
        "artifact_query_read_artifact", "read", r.repository(None, "artifact_id", tier="both", selection="repo_scope")
    ),
    named_tool("artifact_diagram_scaffold", "read", r.repository("entity", tier="both", selection="repo_scope")),
    named_tool("artifact_query_viewpoint", "read", r.viewpoint_query),
    named_tool("artifact_query_witness_chain", "read", r.repository("connection", tier="both", selection="repo_scope")),
    named_tool("artifact_verify", "read", r.repository(tier="both", selection="repo_scope")),
    named_tool("artifact_group", "write", r.group),
    named_tool("artifact_viewpoint", "administer", r.viewpoint_edit),
    named_tool("artifact_bulk_write", "write", r.repository()),
    named_tool("artifact_bulk_delete", "write", r.repository()),
    named_tool("artifact_get_operation", "read", r.deployment),
    named_tool("artifact_admin_reindex", "administer", r.reindex),
    named_tool("artifact_edit_connection", "write", r.connection),
    named_tool("artifact_edit_diagram", "write", r.repository("diagram", "artifact_id")),
    named_tool("artifact_arrange_diagram", "write", r.repository("diagram", "artifact_id")),
    named_tool("artifact_save_changes", "write", r.repository(selection="target")),
    named_tool("assurance_list_vulnerabilities", "read", r.findings),
    named_tool("assurance_scan_ai_candidates", "read", r.deployment),
    named_tool("assurance_aibom_export", "read", r.deployment),
    named_tool("assurance_case_completeness", "read", r.analysis_or_store),
    named_tool("assurance_draft_gsn", "read", r.analysis_or_store),
    named_tool("assurance_stpa_complete", "read", r.analysis_or_store),
    named_tool("assurance_cast_complete", "read", r.analysis_or_store),
    named_tool("assurance_grc_complete", "read", r.analysis_or_store),
    Operation("assurance_query_analyses", "read", r.analysis_or_store, "assurance_list_analyses"),
    Operation(
        "assurance_delete_selected_snapshots", "write", r.snapshot_or_anchor, "assurance_delete_security_snapshot",
        irreversible=True,
    ),
    named_tool("assurance_reconcile_aibom", "read", r.deployment),
    Operation("assurance_prepare_modeling_task", "read", r.node, "assurance_model_this"),
    named_tool("assurance_promotion_preflight", "read", r.store),
)
