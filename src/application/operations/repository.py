"""Policy actions for repository operations."""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    Operation("entities_import_model", "write", r.repository()),
    Operation("entities_list_entities", "read", r.repository("entity", tier="both", selection="scope")),
    Operation("entities_create_entity", "write", r.repository("entity"), "artifact_create_entity"),
    Operation("entities_read_entity", "read", r.repository("entity", "artifact_id", tier="both")),
    Operation("entities_update_entity", "write", r.repository("entity", "artifact_id"), "artifact_edit_entity"),
    Operation("entities_delete_entity", "write", r.repository("entity", "artifact_id"), "artifact_delete_entity"),
    Operation("entities_read_entity_context", "read", r.repository("entity", "artifact_id", tier="both")),
    Operation(
        "connections_read_entity_neighbors",
        "read",
        r.repository("entity", "artifact_id", "entity_id", tier="both", selection="repo_scope"),
        "artifact_query_find_neighbors",
    ),
    Operation("diagrams_read_entity_display_item", "read", r.repository("entity", "artifact_id", tier="both")),
    Operation("entities_read_entity_schema", "read", r.configuration("entity-schema", "artifact_type")),
    Operation(
        "connections_list_connections",
        "read",
        r.repository("entity", "entity_id", tier="both", selection="repo_scope"),
        "artifact_query_find_connections_for",
    ),
    Operation("connections_list_connections_among", "read", r.repository("connection", tier="both")),
    Operation("connections_create_connection", "write", r.repository("connection"), "artifact_add_connection"),
    Operation("connections_update_connection", "write", r.repository("connection", "connection_id")),
    Operation("connections_delete_connection", "write", r.repository("connection", "connection_id")),
    Operation(
        "connections_update_connection_associations", "write", r.connection, "artifact_edit_connection_associations"
    ),
    Operation("connections_cleanup_broken_references", "write", r.repository("connection")),
    Operation(
        "entities_search_artifacts",
        "read",
        r.repository(tier="both", selection="repo_scope"),
        "artifact_query_search_artifacts",
    ),
    Operation("entities_search_display_artifacts", "read", r.repository(tier="both")),
    Operation("diagrams_search_entity_display_items", "read", r.repository("entity", tier="both")),
    Operation("documents_search_reference_artifacts", "read", r.repository(tier="both")),
    Operation(
        "taxonomy_read_repository_stats",
        "read",
        r.repository(tier="both", selection="repo_scope"),
        "artifact_query_stats",
    ),
    Operation("taxonomy_read_backend_identity", "read", r.deployment),
    Operation("taxonomy_read_entity_taxonomy", "read", r.repository("entity", tier="both", selection="scope")),
    Operation("taxonomy_read_authoring_guidance", "read", r.deployment, "artifact_authoring_guidance"),
    Operation("taxonomy_read_write_help", "read", r.deployment, "artifact_help"),
    Operation("taxonomy_list_modules", "read", r.deployment),
    Operation("connections_read_ontology_classification", "read", r.deployment),
    Operation("taxonomy_read_classification_levels", "read", r.deployment),
    Operation("taxonomy_read_element_appearance", "read", r.deployment),
    Operation("connections_read_ontology_pair", "read", r.deployment),
    Operation("connections_read_relation_notations", "read", r.deployment),
    Operation("entities_allocate_identifiers", "read", r.deployment),
    Operation("events_stream_events", "read", r.deployment),
    Operation("diagrams_list_diagrams", "read", r.repository("diagram", tier="both", selection="scope")),
    Operation("diagrams_create_diagram", "write", r.repository("diagram"), "artifact_create_diagram"),
    Operation("diagrams_read_diagram", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_replace_diagram", "write", r.repository("diagram", "artifact_id"), "artifact_replace_diagram"),
    Operation("diagrams_delete_diagram", "write", r.repository("diagram", "artifact_id"), "artifact_delete_diagram"),
    Operation("diagrams_list_diagram_entities", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_read_diagram_entity", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_read_diagram_entity_neighbors", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_list_diagram_connections", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_read_diagram_context", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_read_diagram_svg", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("diagrams_download_diagram_source", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("viewpoints_read_diagram_attribute_panel", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation(
        "viewpoints_read_diagram_viewpoint_projection", "read", r.repository("diagram", "artifact_id", tier="both")
    ),
    Operation("diagrams_sync_diagram_to_model", "write", r.repository("diagram", "artifact_id")),
    Operation("diagrams_update_diagram_classifier_metadata", "write", r.repository("diagram", "artifact_id")),
    Operation("diagrams_update_diagram_attribute_metadata", "write", r.repository("diagram", "artifact_id")),
    Operation("diagrams_set_diagram_edge_label", "write", r.repository("diagram", "artifact_id")),
    Operation(
        "diagrams_read_diagram_layout_geometry",
        "read",
        r.repository("diagram", "artifact_id"),
        "artifact_query_diagram_layout",
    ),
    Operation("diagrams_preview_diagram_layout_geometry", "read", r.repository("diagram", "artifact_id")),
    Operation("diagrams_preview_diagram_layout_shapes", "read", r.repository("diagram", "artifact_id")),
    Operation("diagrams_preview_diagram_parts", "read", r.repository("diagram", "artifact_id")),
    Operation("diagrams_preview_diagram_surround", "read", r.repository("diagram", "artifact_id")),
    Operation("diagrams_patch_diagram_layout", "write", r.repository("diagram", "artifact_id")),
    Operation("diagrams_arrange_diagram_layout", "write", r.repository("diagram", "artifact_id")),
    Operation("diagrams_preview_diagram", "read", r.repository("diagram", tier="both")),
    Operation("diagrams_discover_diagram_entities", "read", r.repository("diagram", tier="both")),
    Operation("diagrams_list_diagram_references", "read", r.repository("diagram", tier="both")),
    Operation("diagrams_read_diagram_image", "read", r.rendered_diagram),
    Operation("matrices_create_matrix", "write", r.repository("diagram"), "artifact_create_matrix"),
    Operation("matrices_replace_matrix", "write", r.repository("diagram", "artifact_id")),
    Operation("matrices_read_matrix_config", "read", r.repository("diagram", "artifact_id", tier="both")),
    Operation("matrices_preview_matrix", "read", r.repository("diagram", tier="both")),
    Operation("diagrams_list_diagram_types", "read", r.deployment),
    Operation("diagrams_read_diagram_type_ui_config", "read", r.configuration("diagram-type", "diagram_type")),
    Operation("diagrams_read_diagram_type_structure", "read", r.configuration("diagram-type", "diagram_type")),
    Operation("diagrams_list_diagram_type_entity_types", "read", r.configuration("diagram-type", "diagram_type")),
    Operation("diagrams_list_diagram_type_connection_types", "read", r.configuration("diagram-type", "diagram_type")),
    Operation(
        "diagrams_list_datatype_types",
        "read",
        r.repository("diagram", tier="both", selection="repo_scope"),
        "artifact_query_datatype_types",
    ),
    Operation("diagrams_list_datatype_type_usages", "read", r.configuration("datatype", "type_id")),
    Operation("candidates_list_candidates", "read", r.repository("candidate-architecture"), "candidate_list"),
    Operation("candidates_create_candidate", "write", r.repository("candidate-architecture"), "candidate_create"),
    Operation(
        "candidates_read_candidate", "read", r.repository("candidate-architecture", "artifact_id"), "candidate_read"
    ),
    Operation(
        "candidates_edit_candidate", "write", r.repository("candidate-architecture", "artifact_id"), "candidate_edit"
    ),
    Operation(
        "candidates_delete_candidate",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_delete",
    ),
    Operation(
        "candidates_apply_candidate", "write", r.repository("candidate-architecture", "artifact_id"), "candidate_apply"
    ),
    Operation(
        "candidates_apply_candidate_as_target_state",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_apply_as_target_state",
    ),
    Operation(
        "candidates_move_candidate_into_baseline",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_move_into_baseline",
    ),
    Operation(
        "candidates_withdraw_candidate_target_state",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_withdraw_target_state",
    ),
    Operation(
        "candidates_save_candidate_diagram",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_save_diagram",
    ),
    Operation(
        "candidates_rebase_candidate",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_rebase",
    ),
    Operation(
        "candidates_record_operation",
        "write",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_record",
    ),
    Operation(
        "candidates_compare_candidate",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        "candidate_compare",
    ),
    Operation(
        "candidates_read_standing", "read", r.repository("candidate-architecture", "artifact_id"), "candidate_standing"
    ),
    Operation("candidates_check_candidates", "read", r.repository("candidate-architecture"), "candidate_check"),
    Operation(
        "candidates_integrate_candidates", "write", r.repository("candidate-architecture"), "candidate_integrate"
    ),
    Operation("candidates_read_candidate_picture", "read", r.repository("candidate-architecture", "artifact_id")),
    Operation(
        "candidates_read_candidate_picture_context", "read", r.repository("candidate-architecture", "artifact_id")
    ),
    Operation("candidates_preview_candidate_picture", "read", r.repository("candidate-architecture", "artifact_id")),
    Operation(
        "candidates_preview_candidate_picture_shapes", "read", r.repository("candidate-architecture", "artifact_id")
    ),
    Operation("documents_start_stress_analysis", "write", r.repository("document"), "analysis_start"),
    Operation("documents_analysis_progress", "read", r.repository("document", "artifact_id"), "analysis_progress"),
    Operation("documents_analysis_incidence", "read", r.repository("document", "artifact_id"), "analysis_incidence"),
    Operation("documents_analysis_test_set", "read", r.repository("document", "artifact_id"), "analysis_test_set"),
    Operation(
        "documents_hold_out_test_set", "write", r.repository("document", "artifact_id"), "analysis_hold_out_test_set"
    ),
    Operation(
        "candidates_read_residuality",
        "read",
        r.repository("candidate-architecture", "artifact_id"),
        "analysis_residuality",
    ),
    Operation(
        "documents_list_stress_perspectives", "read", r.configuration("stress-perspectives"), "analysis_perspectives"
    ),
    Operation("scratchpads_list_scratchpads", "read", r.repository("scratchpad"), "scratchpad_list"),
    Operation("scratchpads_create_scratchpad", "write", r.repository("scratchpad"), "scratchpad_create"),
    Operation("scratchpads_read_scratchpad", "read", r.repository("scratchpad", "artifact_id"), "scratchpad_read"),
    Operation(
        "scratchpads_replace_scratchpad", "write", r.repository("scratchpad", "artifact_id"), "scratchpad_replace"
    ),
    Operation("scratchpads_edit_scratchpad", "write", r.repository("scratchpad", "artifact_id"), "scratchpad_edit"),
    Operation("scratchpads_delete_scratchpad", "write", r.repository("scratchpad", "artifact_id"), "scratchpad_delete"),
    Operation("scratchpads_lift_scratchpad", "write", r.repository("scratchpad", "artifact_id"), "scratchpad_lift"),
    Operation(
        "icons_list_icons", "read", r.repository("icon", tier="both", selection="repo_scope"), "artifact_query_icons"
    ),
    Operation("icons_create_icon", "write", r.repository("icon"), "artifact_create_icon"),
    Operation("icons_preview_shown_icons", "read", r.repository("icon", tier="both")),
    Operation("icons_read_icon", "read", r.repository("icon", "artifact_id", tier="both")),
    Operation("icons_update_icon", "write", r.repository("icon", "artifact_id"), "artifact_edit_icon"),
    Operation("icons_replace_icon", "write", r.repository("icon", "artifact_id"), "artifact_replace_icon"),
    Operation("icons_delete_icon", "write", r.repository("icon", "artifact_id"), "artifact_delete_icon"),
    Operation(
        "icons_share_diagram_icon", "write", r.repository("diagram", "artifact_id", "diagram_id"), "artifact_share_icon"
    ),
    Operation("icons_read_icon_image", "read", r.repository("icon", "artifact_id", tier="both")),
    Operation("documents_list_documents", "read", r.repository("document", tier="both", selection="scope")),
    Operation("documents_create_document", "write", r.repository("document"), "artifact_create_document"),
    Operation("documents_read_document", "read", r.repository("document", "artifact_id", tier="both")),
    Operation("documents_update_document", "write", r.repository("document", "artifact_id"), "artifact_edit_document"),
    Operation(
        "documents_list_document_tables",
        "read",
        r.repository("document", "artifact_id", tier="both", selection="repo_scope"),
        "artifact_query_document_tables",
    ),
    Operation(
        "documents_update_document_table",
        "write",
        r.repository("document", "artifact_id"),
        "artifact_edit_document_table",
    ),
    Operation(
        "documents_delete_document", "write", r.repository("document", "artifact_id"), "artifact_delete_document"
    ),
    Operation("documents_list_document_types", "read", r.configuration("document-type")),
    Operation("documents_read_document_schemata", "read", r.configuration("document-type")),
    Operation("documents_read_free_document_title", "read", r.configuration("document-type", "doc_type")),
    Operation("changes_list_changes", "read", r.repository(), "artifact_list_changes"),
    Operation("changes_discard_change", "write", r.repository(None, "artifact_id"), "artifact_discard_change"),
    Operation("changes_rebase_change", "write", r.repository(None, "artifact_id"), "artifact_rebase_change"),
    Operation("changes_submit_changes", "write", r.repository(tier="both"), "artifact_submit_changes"),
)
