"""Policy actions for the work prepared before it reaches the model: candidate architectures, documents and
the stress workspace, scratchpads, icons and the changes awaiting submission."""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    Operation(
        "candidates_list_candidates", "read", r.repository("candidate-architecture"), "candidate_list", cost="light",
    ),
    Operation(
        "candidates_create_candidate",
        "write",
        r.repository("candidate-architecture"),
        "candidate_create",
        cost="light",
    ),
    Operation(
        "candidates_read_candidate", "read", r.repository("candidate-architecture", "artifact_id"), "candidate_read",
        cost="light",
    ),
    Operation(
        "candidates_edit_candidate", "write", r.repository("candidate-architecture", "artifact_id"), "candidate_edit",
        cost="light",
    ),
    Operation(
        "candidates_delete_candidate",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_delete",
        cost="light",
    ),
    Operation(
        "candidates_apply_candidate", "write", r.repository("candidate-architecture", "artifact_id"), "candidate_apply",
        cost="light",
    ),
    Operation(
        "candidates_apply_candidate_as_target_state",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_apply_as_target_state",
        cost="light",
    ),
    Operation(
        "candidates_move_candidate_into_baseline",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_move_into_baseline",
        cost="light",
    ),
    Operation(
        "candidates_withdraw_candidate_target_state",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_withdraw_target_state",
        cost="light",
    ),
    Operation(
        "candidates_save_candidate_diagram",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_save_diagram",
        cost="heavy",
    ),
    Operation(
        "candidates_rebase_candidate",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_rebase",
        cost="light",
    ),
    Operation(
        "candidates_record_operation",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_record",
        cost="light",
    ),
    Operation(
        "candidates_compare_candidate",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_compare",
        cost="heavy",
    ),
    Operation(
        "candidates_read_standing", "read", r.repository("candidate-architecture", "artifact_id"), "candidate_standing",
        cost="light",
    ),
    Operation(
        "candidates_check_candidates", "read", r.repository("candidate-architecture"), "candidate_check", cost="light",
    ),
    Operation(
        "candidates_integrate_candidates", "write", r.repository("candidate-architecture"), "candidate_integrate",
        cost="light",
    ),
    Operation(
        "candidates_read_candidate_picture",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        cost="heavy",
    ),
    Operation(
        "candidates_read_candidate_picture_context", "read", r.repository("candidate-architecture", "artifact_id"),
        cost="light",
    ),
    Operation(
        "candidates_preview_candidate_picture",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        cost="heavy",
    ),
    Operation(
        "candidates_preview_candidate_picture_shapes", "read", r.repository("candidate-architecture", "artifact_id"),
        cost="heavy",
    ),
    Operation("documents_start_stress_analysis", "write", r.repository("document"), "analysis_start", cost="light"),
    Operation(
        "documents_analysis_progress",
        "read",
        r.repository("document", "artifact_id"),
        "analysis_progress",
        cost="light",
    ),
    Operation(
        "documents_analysis_incidence",
        "read",
        r.repository("document", "artifact_id"),
        "analysis_incidence",
        cost="light",
    ),
    Operation(
        "documents_analysis_test_set",
        "read",
        r.repository("document", "artifact_id"),
        "analysis_test_set",
        cost="light",
    ),
    Operation(
        "documents_hold_out_test_set", "write", r.repository("document", "artifact_id"), "analysis_hold_out_test_set",
        cost="light",
    ),
    Operation(
        "candidates_read_residuality",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        "analysis_residuality",
        cost="light",
    ),
    Operation(
        "documents_list_stress_perspectives", "read", r.configuration("stress-perspectives"), "analysis_perspectives",
        cost="light",
    ),
    Operation("scratchpads_list_scratchpads", "read", r.repository("scratchpad"), "scratchpad_list", cost="light"),
    Operation("scratchpads_create_scratchpad", "write", r.repository("scratchpad"), "scratchpad_create", cost="light"),
    Operation(
        "scratchpads_read_scratchpad",
        "read",
        r.repository("scratchpad", "artifact_id"),
        "scratchpad_read",
        cost="light",
    ),
    Operation(
        "scratchpads_replace_scratchpad", "write", r.repository("scratchpad", "artifact_id"), "scratchpad_replace",
        cost="light",
    ),
    Operation(
        "scratchpads_edit_scratchpad",
        "write",
        r.repository("scratchpad", "artifact_id"),
        "scratchpad_edit",
        cost="light",
    ),
    Operation(
        "scratchpads_delete_scratchpad",
        "write",
        r.repository("scratchpad", "artifact_id"),
        "scratchpad_delete",
        cost="light",
    ),
    Operation(
        "scratchpads_lift_scratchpad",
        "write",
        r.repository("scratchpad", "artifact_id"),
        "scratchpad_lift",
        cost="heavy",
    ),
    Operation(
        "icons_list_icons", "read", r.repository("icon", tier="both", selection="repo_scope"), "artifact_query_icons",
        cost="light",
    ),
    Operation("icons_create_icon", "write", r.repository("icon"), "artifact_create_icon", cost="light"),
    Operation("icons_preview_shown_icons", "read", r.repository("icon", tier="both"), cost="light"),
    Operation("icons_read_icon", "read", r.repository("icon", "artifact_id", tier="both"), cost="light"),
    Operation("icons_update_icon", "write", r.repository("icon", "artifact_id"), "artifact_edit_icon", cost="light"),
    Operation(
        "icons_replace_icon", "write", r.repository("icon", "artifact_id"), "artifact_replace_icon", cost="heavy",
    ),
    Operation("icons_delete_icon", "write", r.repository("icon", "artifact_id"), "artifact_delete_icon", cost="light"),
    Operation(
        "icons_share_diagram_icon",
        "write",
        r.repository("diagram", "artifact_id", "diagram_id"),
        "artifact_share_icon",
        cost="heavy",
    ),
    Operation("icons_read_icon_image", "read", r.repository("icon", "artifact_id", tier="both"), cost="light"),
    Operation(
        "documents_list_documents", "read", r.repository("document", tier="both", selection="scope"), cost="light",
    ),
    Operation("documents_create_document", "write", r.repository("document"), "artifact_create_document", cost="light"),
    Operation("documents_read_document", "read", r.repository("document", "artifact_id", tier="both"), cost="light"),
    Operation(
        "documents_update_document",
        "write",
        r.repository("document", "artifact_id"),
        "artifact_edit_document",
        cost="light",
    ),
    Operation(
        "documents_list_document_tables",
        "read",
        r.repository("document", "artifact_id", tier="both", selection="repo_scope"),
        "artifact_query_document_tables",
        cost="light",
    ),
    Operation(
        "documents_update_document_table",
        "write",
        r.repository("document", "artifact_id"),
        "artifact_edit_document_table",
        cost="light",
    ),
    Operation(
        "documents_delete_document", "write", r.repository("document", "artifact_id"), "artifact_delete_document",
        cost="light",
    ),
    Operation("documents_list_document_types", "read", r.configuration("document-type"), cost="light"),
    Operation("documents_read_document_schemata", "read", r.configuration("document-type"), cost="light"),
    Operation("documents_read_free_document_title", "read", r.configuration("document-type", "doc_type"), cost="light"),
    Operation("changes_list_changes", "read", r.repository(), "artifact_list_changes", cost="light"),
    Operation(
        "changes_discard_change", "write", r.repository(None, "artifact_id"), "artifact_discard_change", cost="light",
    ),
    Operation(
        "changes_rebase_change", "write", r.repository(None, "artifact_id"), "artifact_rebase_change", cost="light",
    ),
    Operation("changes_submit_changes", "write", r.repository(tier="both"), "artifact_submit_changes", cost="heavy"),
    # What engagements propose to the enterprise repository, read and decided where authority over it is held.
    Operation("changes_list_reviews", "read", r.enterprise_review, "artifact_list_reviews", cost="heavy"),
    Operation("changes_read_review", "read", r.enterprise_review, "artifact_read_review", cost="heavy"),
    Operation("changes_accept_changes", "write", r.enterprise_review, "artifact_accept_changes", cost="heavy"),
    Operation("changes_reject_changes", "write", r.enterprise_review, "artifact_reject_changes", cost="heavy"),
    # What the proposing engagement is shown of the rejections of its work.
    Operation("changes_list_notices", "read", r.repository(), "artifact_list_change_notices", cost="light"),
    Operation("changes_clear_notice", "write", r.repository(), "artifact_clear_change_notice", cost="light"),
    Operation(
        "changes_take_back_promotions", "write", r.repository(tier="both"), "artifact_take_back_promotions",
        cost="heavy",
    ),
)
