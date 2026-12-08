"""Policy actions for platform operations."""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    # The agent skills the architecture read mount serves (skills/list, skills/get, resources/read): the
    # product's own instructions for its tools, read by anyone the mount admits.
    Operation("skills_read", "read", r.deployment, cost="light"),
    Operation("groups_list_groups", "read", r.configuration("group"), cost="light"),
    Operation("groups_create_group", "write", r.configuration("group"), cost="light"),
    Operation("groups_update_group", "write", r.configuration("group", "kind", "slug"), cost="light"),
    Operation("groups_delete_group", "write", r.configuration("group", "kind", "slug"), cost="light"),
    Operation("groups_rename_group", "write", r.configuration("group", "kind", "slug"), cost="light"),
    Operation("groups_archive_group", "write", r.configuration("group", "kind", "slug"), cost="light"),
    Operation("groups_unarchive_group", "write", r.configuration("group", "kind", "slug"), cost="light"),
    Operation("viewpoints_list_viewpoints", "read", r.configuration("viewpoint"), cost="light"),
    Operation("viewpoints_create_viewpoint", "administer", r.configuration("viewpoint"), cost="light"),
    Operation("viewpoints_replace_viewpoint", "administer", r.configuration("viewpoint", "slug"), cost="light"),
    Operation("viewpoints_delete_viewpoint", "administer", r.configuration("viewpoint", "slug"), cost="light"),
    Operation("viewpoints_list_viewpoint_referencers", "read", r.configuration("viewpoint", "slug"), cost="light"),
    Operation("viewpoints_read_viewpoint_pins", "read", r.configuration("viewpoint-pins"), cost="light"),
    Operation("viewpoints_replace_viewpoint_pins", "write", r.configuration("viewpoint-pins"), cost="light"),
    Operation("viewpoints_read_criteria_catalog", "read", r.deployment, cost="light"),
    Operation("viewpoints_execute_viewpoint", "read", r.rows(), cost="heavy"),
    Operation("viewpoints_execute_viewpoint_diagram", "read", r.rows(), cost="heavy"),
    Operation("viewpoints_execute_viewpoint_projection", "read", r.rows(), cost="heavy"),
    Operation("viewpoints_export_viewpoint_csv", "read", r.rows(), cost="heavy"),
    Operation("viewpoints_export_viewpoint_render", "read", r.rows(), cost="heavy"),
    Operation("viewpoints_summarize_viewpoint", "read", r.rows(), cost="heavy"),
    Operation("sync_read_sync_status", "read", r.repository(tier="both"), "artifact_query_sync_status", cost="light"),
    Operation("sync_read_sync_changes", "read", r.repository(tier="both"), cost="heavy"),
    Operation("sync_save_engagement", "write", r.repository(), cost="heavy"),
    Operation("sync_save_enterprise", "write", r.repository(tier="enterprise"), cost="heavy"),
    Operation(
        "sync_submit_enterprise", "write", r.repository(tier="enterprise"), "artifact_submit_for_review", cost="heavy",
    ),
    Operation(
        "sync_withdraw_enterprise", "write", r.repository(tier="enterprise"), "artifact_withdraw_changes", cost="heavy",
    ),
    Operation("sync_supply_credentials", "administer", r.deployment, cost="heavy"),
    Operation("promotion_plan_promotion", "read", r.repository(tier="both"), cost="heavy"),
    Operation(
        "promotion_execute_promotion", "write", r.repository(tier="enterprise"), "artifact_promote_to_enterprise",
        cost="heavy",
    ),
    Operation("admin_read_server_info", "read", r.deployment, cost="light"),
    Operation("admin_create_entity", "administer", r.repository("entity", tier="enterprise"), cost="light"),
    Operation(
        "admin_update_entity", "administer", r.repository("entity", "artifact_id", tier="enterprise"), cost="light",
    ),
    Operation(
        "admin_delete_entity", "administer", r.repository("entity", "artifact_id", tier="enterprise"), cost="light",
    ),
    Operation("admin_create_connection", "administer", r.repository("connection", tier="enterprise"), cost="light"),
    Operation(
        "admin_delete_connection",
        "administer",
        r.repository("connection", "connection_id", tier="enterprise"),
        cost="light",
    ),
    Operation("admin_create_diagram", "administer", r.repository("diagram", tier="enterprise"), cost="heavy"),
    Operation(
        "admin_delete_diagram", "administer", r.repository("diagram", "artifact_id", tier="enterprise"), cost="light",
    ),
)
