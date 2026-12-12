"""Exercise live registrations through the same discovery contracts that clients see."""

import asyncio
from collections.abc import Mapping

import pytest

from src.application.operations import CATALOG, OperationCatalog
from src.application.operations.entry import Operation
from src.application.operations.resolvers import deployment
from src.domain.artifact_id import connection_id
from src.domain.operation_resource import (
    AssuranceResource,
    AssuranceStoreItem,
    ConfigurationResource,
    Deployment,
    EnterpriseReview,
    RepositoryResource,
)
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write
from src.infrastructure.mcp.operation_server import OperationServer
from src.infrastructure.rest.route_policy import BY_KEY, BY_OPERATION

_SOURCE = "ENT@123.abc"
_TARGET = "ENT@124.def"
# Representative identity projections of validated requests. Keep the two transport
# spellings independent of the catalog, including a connection's composite REST id.
_VALUES = {
    "artifact_id": _SOURCE,
    "entity_id": _SOURCE,
    "diagram_id": _SOURCE,
    "source_entity": _SOURCE,
    "target_entity": _TARGET,
    "connection_type": "depends-on",
    "connection_id": connection_id(_SOURCE, _TARGET, "depends-on"),
    "arch_artifact_id": _SOURCE,
    "anchor_entity_id": _SOURCE,
    "assurance_node_id": "node-A",
    "node_id": "node-A",
    "repo_scope": "both",
    "target": "engagement",
    "scope": None,
}


def _arguments(names: list[str]) -> dict[str, object]:
    return {name: _VALUES.get(name, name + "-sample") for name in names}


def test_published_operations_have_exactly_one_used_row_and_resolve_identity() -> None:
    paths = _build_app().openapi()["paths"]
    rest_resources = {}
    for path, methods in paths.items():
        for method, spec in methods.items():
            row = BY_KEY[method.upper(), path]
            operation = row.operation
            assert operation.operation_id == spec["operationId"]
            # A read changes nothing and a write changes something. Administration is either: listing
            # every account's tokens changes nothing and is still not an ordinary read.
            if operation.action != "administer":
                assert (operation.action == "read") == (row.mutation_domain == "none"), operation
            names = [p["name"] for p in spec.get("parameters", []) if p["in"] in ("query", "path")]
            arguments = _arguments(names)
            if row.operation_id in ("assurance_model_this", "assurance_register_arch_ref"):
                arguments["assurance_node_id"] = "node-A"
            # A shared store-wide request is valid for both transports.
            if "analysis_id" not in row.identity_parameters:
                arguments.pop("analysis_id", None)
            resource = operation.resolve(arguments)
            assert isinstance(resource, (
                Deployment, RepositoryResource, ConfigurationResource, AssuranceResource, AssuranceStoreItem,
                EnterpriseReview,
            )), operation
            rest_resources[operation.operation_id] = resource
    assert rest_resources.keys() == BY_OPERATION.keys()

    tools_seen: dict[str, set[str]] = {}
    used = set(rest_resources)
    for mount, server in (
        ("read", mcp_read), ("write", mcp_write),
        ("assurance-read", mcp_assurance_read), ("assurance-write", mcp_assurance_write),
    ):
        for tool in asyncio.run(server.list_tools()):
            mounts = tools_seen.setdefault(tool.name, set())
            assert mount not in mounts
            mounts.add(mount)
            assert tool.meta is not None
            operation = CATALOG.by_id[tool.meta["operation_id"]]
            assert CATALOG.by_tool[tool.name] is operation
            used.add(operation.operation_id)
            args = _arguments(list(tool.input_schema["properties"]))
            if "analysis_id" not in tool.input_schema.get("required", []):
                args.pop("analysis_id", None)
            if tool.name == "assurance_assign_provenance":
                args["analysis_id"] = "analysis_id-sample"
            resource = operation.resolve(args)
            if operation.operation_id in rest_resources:
                assert resource == rest_resources[operation.operation_id], tool.name
            if server in (mcp_read, mcp_assurance_read):
                assert operation.action == "read", tool.name
        # What a mount serves besides tools — the skills and their files — is read under one operation.
        if server.resource_operation is not None:
            reads_resources = CATALOG.by_id[server.resource_operation]
            assert reads_resources.action == "read" and reads_resources.tool_name is None, mount
            used.add(reads_resources.operation_id)
    assert tools_seen.keys() == CATALOG.by_tool.keys()
    assert {name: mounts for name, mounts in tools_seen.items() if len(mounts) > 1} == {
        "artifact_help": {"read", "write"},
        "artifact_authoring_guidance": {"read", "write"},
    }
    assert used == set(CATALOG.by_id)


@pytest.mark.parametrize(
    ("tool", "args", "expected"),
    [
        (
            "artifact_query_read_artifact",
            {"artifact_id": _SOURCE + ".title", "repo_scope": "enterprise"},
            RepositoryResource("enterprise", artifact_id=_SOURCE),
        ),
        (
            "artifact_edit_connection_associations",
            {"source_entity": _SOURCE, "target_entity": _TARGET, "connection_type": "depends-on"},
            RepositoryResource("engagement", "connection", connection_id(_SOURCE, _TARGET, "depends-on")),
        ),
        ("artifact_save_changes", {"target": "enterprise"}, RepositoryResource("enterprise")),
        ("artifact_query_find_neighbors", {"entity_id": _TARGET}, RepositoryResource("both", "entity", _TARGET)),
        ("assurance_risk_register", {"analysis_id": "analysis-B"}, AssuranceResource("analysis-B")),
        ("assurance_create_node", {"analysis_id": "analysis-C"}, AssuranceResource("analysis-C")),
        ("assurance_add_analysis_member", {"analysis_id": "A", "node_id": "N"}, AssuranceResource("A", "N")),
        (
            "assurance_delete_security_snapshot",
            {"anchor_entity_id": _SOURCE},
            AssuranceStoreItem("architecture-anchor", _SOURCE),
        ),
        (
            "artifact_admin_reindex",
            {"scope": "entity", "short_id": _SOURCE},
            RepositoryResource("engagement", "entity", _SOURCE),
        ),
    ],
)
def test_resource_depends_on_call_identity(tool: str, args: Mapping[str, object], expected: object) -> None:
    assert CATALOG.by_tool[tool].resolve(args) == expected


def test_registration_refuses_missing_ambiguous_and_incomplete_rows() -> None:
    server = OperationServer("test")
    with pytest.raises(KeyError, match="unclassified"):
        server.add_tool(lambda: None, name="unclassified")
    with pytest.raises(ValueError, match="resolver"):
        Operation("invalid", "write", None, cost="light")  # type: ignore[arg-type]
    op = Operation("one", "read", deployment, "a_tool", cost="light")
    with pytest.raises(ValueError, match="Duplicate operation"):
        OperationCatalog((op, op))
    with pytest.raises(ValueError, match="Duplicate tool"):
        OperationCatalog((op, Operation("two", "write", deployment, "a_tool", cost="light")))


def test_explicit_operation_id_cannot_bypass_catalog_registration() -> None:
    from fastapi import FastAPI

    from src.infrastructure.rest.contracts.operation_ids import verify_registered_operations

    app = FastAPI()
    app.add_api_route("/api/unclassified", lambda: None, methods=["POST"], operation_id="explicit")
    with pytest.raises(KeyError, match="unclassified"):
        verify_registered_operations(app)


# These reviewed pairs distinguish actions with identical target shapes, such as update and delete.
# Changing either transport's public mapping requires reviewing its counterpart.
_SHARED_OPERATIONS = """
artifact_query_caller_access access_read_state
artifact_query_sync_status sync_read_sync_status
artifact_create_entity entities_create_entity
artifact_edit_entity entities_update_entity
artifact_delete_entity entities_delete_entity
artifact_query_find_neighbors connections_read_entity_neighbors
artifact_query_find_connections_for connections_list_connections
artifact_add_connection connections_create_connection
artifact_edit_connection_associations connections_update_connection_associations
artifact_query_search_artifacts entities_search_artifacts
artifact_query_stats taxonomy_read_repository_stats
artifact_authoring_guidance taxonomy_read_authoring_guidance
artifact_help taxonomy_read_write_help
artifact_create_diagram diagrams_create_diagram
artifact_replace_diagram diagrams_replace_diagram
artifact_patch_diagram diagrams_patch_diagram
artifact_delete_diagram diagrams_delete_diagram
artifact_query_diagram_layout diagrams_read_diagram_layout_geometry
artifact_create_matrix matrices_create_matrix
artifact_query_datatype_types diagrams_list_datatype_types
candidate_list candidates_list_candidates
candidate_create candidates_create_candidate
candidate_read candidates_read_candidate
candidate_edit candidates_edit_candidate
candidate_delete candidates_delete_candidate
candidate_apply candidates_apply_candidate
candidate_apply_as_target_state candidates_apply_candidate_as_target_state
candidate_move_into_baseline candidates_move_candidate_into_baseline
candidate_withdraw_target_state candidates_withdraw_candidate_target_state
candidate_save_diagram candidates_save_candidate_diagram
candidate_rebase candidates_rebase_candidate
candidate_record candidates_record_operation
candidate_compare candidates_compare_candidate
candidate_standing candidates_read_standing
candidate_check candidates_check_candidates
candidate_integrate candidates_integrate_candidates
analysis_start documents_start_stress_analysis
analysis_progress documents_analysis_progress
analysis_incidence documents_analysis_incidence
analysis_test_set documents_analysis_test_set
analysis_hold_out_test_set documents_hold_out_test_set
analysis_residuality candidates_read_residuality
analysis_perspectives documents_list_stress_perspectives
scratchpad_list scratchpads_list_scratchpads
scratchpad_create scratchpads_create_scratchpad
scratchpad_read scratchpads_read_scratchpad
scratchpad_replace scratchpads_replace_scratchpad
scratchpad_edit scratchpads_edit_scratchpad
scratchpad_delete scratchpads_delete_scratchpad
scratchpad_lift scratchpads_lift_scratchpad
artifact_query_icons icons_list_icons
artifact_create_icon icons_create_icon
artifact_edit_icon icons_update_icon
artifact_replace_icon icons_replace_icon
artifact_delete_icon icons_delete_icon
artifact_share_icon icons_share_diagram_icon
artifact_create_document documents_create_document
artifact_edit_document documents_update_document
artifact_query_document_tables documents_list_document_tables
artifact_edit_document_table documents_update_document_table
artifact_delete_document documents_delete_document
artifact_list_changes changes_list_changes
artifact_list_reviews changes_list_reviews
artifact_read_review changes_read_review
artifact_accept_changes changes_accept_changes
artifact_reject_changes changes_reject_changes
artifact_list_change_notices changes_list_notices
artifact_clear_change_notice changes_clear_notice
artifact_take_back_promotions changes_take_back_promotions
artifact_cleanup_broken_references connections_cleanup_broken_references
artifact_discard_change changes_discard_change
artifact_rebase_change changes_rebase_change
artifact_submit_changes changes_submit_changes
artifact_submit_for_review sync_submit_enterprise
artifact_withdraw_changes sync_withdraw_enterprise
artifact_promote_to_enterprise promotion_execute_promotion
assurance_create_analysis assurance_create_analysis
assurance_update_analysis assurance_update_analysis
assurance_delete_analysis assurance_delete_analysis
assurance_file_analysis assurance_file_analysis
assurance_create_node assurance_create_analysis_node
assurance_add_analysis_member assurance_add_participating_node
assurance_remove_analysis_member assurance_remove_participating_node
assurance_fmea_matrix assurance_read_analysis_matrix
assurance_list_nodes assurance_list_nodes
assurance_read_node assurance_read_node
assurance_edit_node assurance_update_node
assurance_delete_node assurance_delete_node
assurance_assign_provenance assurance_assign_node_provenance
assurance_set_fmea_factor assurance_record_factor_assessment
assurance_fmea_factors assurance_read_failure_mode_factors
assurance_list_edges assurance_list_edges
assurance_add_edge assurance_create_edge
assurance_delete_edge assurance_delete_edge
assurance_create_group assurance_create_group
assurance_delete_group assurance_delete_group
assurance_guidance assurance_read_guidance
assurance_store_status assurance_read_store_status
assurance_stats assurance_read_stats
assurance_coverage assurance_read_coverage
assurance_risk_register assurance_read_risk_register
assurance_verify assurance_verify_store
assurance_seal_baseline assurance_seal_baseline
assurance_register_arch_ref assurance_register_arch_ref
assurance_remove_arch_ref assurance_remove_arch_ref
assurance_retarget_arch_refs assurance_retarget_arch_refs
assurance_list_bom_components assurance_list_security_components
assurance_security_metrics assurance_read_security_metrics
assurance_ingest_security_signals assurance_ingest_security_signals
assurance_record_vex_assessment assurance_record_vex_assessment
assurance_security_stats assurance_read_security_stats
assurance_vulnerability_impact assurance_read_vulnerability_impact
artifact_aibom_coverage assurance_read_aibom_coverage
artifact_aibom_export assurance_export_aibom
"""


def test_equivalent_public_commands_share_the_reviewed_id() -> None:
    expected = dict(line.split() for line in _SHARED_OPERATIONS.splitlines() if line)
    shared = {name: op.operation_id for name, op in CATALOG.by_tool.items() if op.operation_id in BY_OPERATION}
    assert shared == expected
