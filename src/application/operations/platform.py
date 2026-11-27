"""Policy actions for platform operations."""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    Operation("groups_list_groups", "read", r.configuration("group")),
    Operation("groups_create_group", "write", r.configuration("group")),
    Operation("groups_update_group", "write", r.configuration("group", "kind", "slug")),
    Operation("groups_delete_group", "write", r.configuration("group", "kind", "slug")),
    Operation("groups_rename_group", "write", r.configuration("group", "kind", "slug")),
    Operation("groups_archive_group", "write", r.configuration("group", "kind", "slug")),
    Operation("groups_unarchive_group", "write", r.configuration("group", "kind", "slug")),
    Operation("viewpoints_list_viewpoints", "read", r.configuration("viewpoint")),
    Operation("viewpoints_create_viewpoint", "administer", r.configuration("viewpoint")),
    Operation("viewpoints_replace_viewpoint", "administer", r.configuration("viewpoint", "slug")),
    Operation("viewpoints_delete_viewpoint", "administer", r.configuration("viewpoint", "slug")),
    Operation("viewpoints_list_viewpoint_referencers", "read", r.configuration("viewpoint", "slug")),
    Operation("viewpoints_read_viewpoint_pins", "read", r.configuration("viewpoint-pins")),
    Operation("viewpoints_replace_viewpoint_pins", "write", r.configuration("viewpoint-pins")),
    Operation("viewpoints_read_criteria_catalog", "read", r.deployment),
    Operation("viewpoints_execute_viewpoint", "read", r.repository(tier="both")),
    Operation("viewpoints_execute_viewpoint_diagram", "read", r.repository(tier="both")),
    Operation("viewpoints_execute_viewpoint_projection", "read", r.repository(tier="both")),
    Operation("viewpoints_export_viewpoint_csv", "read", r.repository(tier="both")),
    Operation("viewpoints_export_viewpoint_render", "read", r.repository(tier="both")),
    Operation("viewpoints_summarize_viewpoint", "read", r.repository(tier="both")),
    Operation("sync_read_sync_status", "read", r.repository(tier="both")),
    Operation("sync_read_sync_changes", "read", r.repository(tier="both")),
    Operation("sync_save_engagement", "write", r.repository()),
    Operation("sync_save_enterprise", "write", r.repository(tier="enterprise")),
    Operation("sync_submit_enterprise", "write", r.repository(tier="enterprise"), "artifact_submit_for_review"),
    Operation("sync_withdraw_enterprise", "write", r.repository(tier="enterprise"), "artifact_withdraw_changes"),
    Operation("sync_supply_credentials", "administer", r.deployment),
    Operation("promotion_plan_promotion", "read", r.repository(tier="both")),
    Operation(
        "promotion_execute_promotion", "write", r.repository(tier="enterprise"), "artifact_promote_to_enterprise"
    ),
    Operation("admin_read_server_info", "read", r.deployment),
    Operation("admin_create_entity", "administer", r.repository("entity", tier="enterprise")),
    Operation("admin_update_entity", "administer", r.repository("entity", "artifact_id", tier="enterprise")),
    Operation("admin_delete_entity", "administer", r.repository("entity", "artifact_id", tier="enterprise")),
    Operation("admin_create_connection", "administer", r.repository("connection", tier="enterprise")),
    Operation("admin_delete_connection", "administer", r.repository("connection", "connection_id", tier="enterprise")),
    Operation("admin_create_diagram", "administer", r.repository("diagram", tier="enterprise")),
    Operation("admin_delete_diagram", "administer", r.repository("diagram", "artifact_id", tier="enterprise")),
)
