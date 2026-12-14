"""REST mutation manifest: every architecture-repository mutator's authorization identity, and
the explicit classification of write-shaped operations that mutate nothing.

Handlers execute their writes exclusively through ``state.authorized_write`` /
``state.authorized_write_async``, passing their **operation id**; the helper refuses an operation
without a manifest row, so an unclassified mutator cannot execute.

Keyed by operation id, not by ``(METHOD, path)``. Four registries used to hold their own copy of a
route's path, and the copy inside each handler was the one no equality test could see: a decorator
renamed without its ``authorized_write`` tuple failed the live write closed while the suite stayed
green. An operation id is stable across a rename, so the authorization identity no longer moves when
the address does — and the route-policy manifest, which owns the address, is where a rename lands.

This remains a *second* declaration, deliberately: the route policy says an operation mutates the
repository, and this says with what intent and against which root. Two independently maintained sets
compared for equality is what makes the fitness function an oracle rather than a tautology.

Operations under ``/api/assurance`` mutate the confidential assurance store, which owns its own
unlock and capability gating — they are outside this manifest by design, and a fitness function
asserts that no repository mutator hides under that prefix.
"""

from __future__ import annotations

from src.application.mutation_authorization import (
    DiscardWrite,
    MutationIntent,
    MutationRequest,
    PromotionWrite,
    ProposalWrite,
    RepositoryWrite,
)

ASSURANCE_ROUTE_PREFIX = "/api/assurance"

_ENGAGEMENT_OPERATIONS: tuple[str, ...] = (
    "changes_clear_notice",
    "changes_discard_change",
    "connections_cleanup_broken_references",
    "connections_create_connection",
    "connections_delete_connection",
    "connections_update_connection",
    "connections_update_connection_associations",
    "diagrams_arrange_diagram_layout",
    "diagrams_create_diagram",
    "diagrams_delete_diagram",
    "diagrams_patch_diagram",
    "diagrams_patch_diagram_layout",
    "diagrams_replace_diagram",
    "diagrams_set_diagram_edge_label",
    "diagrams_sync_diagram_to_model",
    "diagrams_update_diagram_attribute_metadata",
    "diagrams_update_diagram_classifier_metadata",
    "documents_create_document",
    "documents_delete_document",
    "documents_update_document",
    "documents_update_document_table",
    "entities_create_entity",
    "entities_delete_entity",
    "entities_import_model",
    "entities_update_entity",
    "groups_archive_group",
    "groups_create_group",
    "groups_delete_group",
    "groups_rename_group",
    "groups_unarchive_group",
    "groups_update_group",
    "icons_create_icon",
    "icons_delete_icon",
    "icons_replace_icon",
    "icons_share_diagram_icon",
    "icons_update_icon",
    "matrices_create_matrix",
    "matrices_replace_matrix",
    "candidates_create_candidate",
    "candidates_apply_candidate",
    "candidates_apply_candidate_as_target_state",
    "candidates_move_candidate_into_baseline",
    "candidates_withdraw_candidate_target_state",
    "candidates_delete_candidate",
    "candidates_edit_candidate",
    "candidates_integrate_candidates",
    "candidates_rebase_candidate",
    "candidates_save_candidate_diagram",
    "candidates_record_operation",
    "documents_start_stress_analysis",
    "documents_hold_out_test_set",
    "scratchpads_create_scratchpad",
    "scratchpads_delete_scratchpad",
    "scratchpads_edit_scratchpad",
    "scratchpads_lift_scratchpad",
    "scratchpads_replace_scratchpad",
    "sync_save_engagement",
    "viewpoints_create_viewpoint",
    "viewpoints_delete_viewpoint",
    "viewpoints_replace_viewpoint",
    "viewpoints_replace_viewpoint_pins",
)

_ADMIN_OPERATIONS: tuple[str, ...] = (
    "admin_create_connection",
    "admin_create_diagram",
    "admin_create_entity",
    "admin_delete_connection",
    "admin_delete_diagram",
    "admin_delete_entity",
    "admin_update_entity",
)

_ENGAGEMENT_INTENT: MutationIntent = "engagement_authoring"
_ADMIN_INTENT: MutationIntent = "enterprise_admin_authoring"

REST_MUTATION_MANIFEST: dict[str, MutationIntent] = {
    **{operation: _ENGAGEMENT_INTENT for operation in _ENGAGEMENT_OPERATIONS},
    **{operation: _ADMIN_INTENT for operation in _ADMIN_OPERATIONS},
    # Both reach the remote: one publishes the review branch, the other replaces it. A rebase of a
    # draft touches nothing upstream, but the intent is the operation's, not the argument's.
    "changes_rebase_change": "enterprise_proposal",
    "changes_submit_changes": "enterprise_proposal",
    # An accept commits to the enterprise `main` and both record the decision on its remote. Who decides is the
    # `enterprise-maintainer` role's, through the policy engine; no deployment flag gates it.
    "changes_accept_changes": "enterprise_review",
    "changes_reject_changes": "enterprise_review",
    "promotion_execute_promotion": "promotion",
    # The inverse of a promotion over the same two roots: the engagement gets the artifact back and the
    # enterprise checkout stops holding it.
    "changes_take_back_promotions": "promotion",
    "sync_save_enterprise": "enterprise_save",
    "sync_submit_enterprise": "enterprise_submit",
    "sync_withdraw_enterprise": "enterprise_discard",
}

#: Write-shaped operations that change what the running process may do, never a repository: their
#: route rows say `mutation_domain="process"` and are gated as local operator requests.
PROCESS_STATE_REST_OPERATIONS: frozenset[str] = frozenset({
    "sync_supply_credentials",
})

#: Write-shaped operations that change the identity store — a session, a token, an account — and no
#: repository: their route rows say `mutation_domain="identity"`. They never reach the write queue; what
#: each may do is decided by the access decision every operation runs behind, and by the use case itself.
IDENTITY_REST_OPERATIONS: frozenset[str] = frozenset({
    "access_open_session",
    "access_close_session",
    "access_update_own_profile",
    "access_end_session",
    "access_end_other_sessions",
    "access_create_token",
    "access_revoke_token",
    "access_acknowledge_token_addresses",
    "access_revoke_any_token",
    "access_end_client_grant",
    "access_end_any_client_grant",
    "access_replace_password",
    "access_make_identity_changes",
    "access_update_group",
    "access_delete_group",
    "access_create_account",
    "access_update_account",
    "access_create_password_link",
    "access_create_password_reset",
    "access_replace_password_by_link",
    "access_assign_engagement_role",
    "access_remove_engagement_role",
    "access_assign_deployment_role",
    "access_remove_deployment_role",
    "access_replace_policy_set",
    "access_create_space",
    "access_update_space",
    "access_delete_space",
    "access_create_group",
    "access_add_group_member",
    "access_remove_group_member",
    "access_replace_oauth_authorization",
    "access_replace_password_link_validity",
    "access_replace_assurance_transport",
})

#: Write-shaped operations that change which repositories the deployment serves: their route rows say
#: `mutation_domain="deployment"`. An attach clones a repository into the engagements directory, an
#: upgrade commits to an engagement's repository and pushes it, both as the machine account and outside
#: the write queue — a repository attached for an upgrade is one nobody may write through it — and each
#: also records the engagement in the access store. A system administrator's, from a session.
DEPLOYMENT_REST_OPERATIONS: frozenset[str] = frozenset({
    "access_attach_engagement",
    "access_detach_engagement",
    "access_upgrade_engagement",
})

#: Write-shaped operations that mutate nothing: previews, plans, query execution/exports, and
#: non-persistent identifier minting.
NON_MUTATING_REST_OPERATIONS: frozenset[str] = frozenset({
    "connections_check_relationships",
    "connections_list_connections_among",
    "access_preview_policy_set",
    "candidates_check_candidates",
    "candidates_preview_candidate_picture",
    "candidates_preview_candidate_picture_shapes",
    "diagrams_preview_diagram",
    "diagrams_preview_diagram_layout_geometry",
    "diagrams_preview_diagram_layout_shapes",
    "diagrams_preview_diagram_parts",
    "diagrams_preview_diagram_surround",
    "entities_allocate_identifiers",
    "icons_preview_shown_icons",
    "matrices_preview_matrix",
    "promotion_plan_promotion",
    "viewpoints_execute_viewpoint",
    "viewpoints_execute_viewpoint_diagram",
    "viewpoints_execute_viewpoint_projection",
    "viewpoints_export_viewpoint_csv",
    "viewpoints_export_viewpoint_render",
    "viewpoints_summarize_viewpoint",
})


#: Assurance reads that carry their input in a body and leave the confidential store untouched.
NON_MUTATING_ASSURANCE_REST_OPERATIONS: frozenset[str] = frozenset({
    "assurance_export_aibom",
    "assurance_list_edges_among",
})


def build_rest_request(operation_id: str) -> MutationRequest:
    """Build the MutationRequest for a manifested operation from the configured roots.

    Raises LookupError for an unmanifested operation — an unclassified mutator cannot execute a
    repository mutation, and failing here fails it closed at the request rather than in review.
    """
    from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415

    intent = REST_MUTATION_MANIFEST.get(operation_id)
    if intent is None:
        raise LookupError(
            f"No REST mutation manifest row for operation {operation_id!r} — classify the "
            "operation before it may execute a repository mutation."
        )
    match intent:
        case "engagement_authoring" | "maintenance":
            root = gui_state.maybe_engagement_root()
            if root is None:
                raise LookupError("Engagement repository is not initialised")
            return MutationRequest(intent, RepositoryWrite(root))
        case "promotion":
            engagement, enterprise = gui_state.get_both_roots()
            return MutationRequest(intent, PromotionWrite(engagement, enterprise))
        case "enterprise_proposal":
            # Both roots, like promotion: a submission reads the changes held in one and writes the
            # other. Its own intent rather than promotion's, because promotion copies an engagement
            # artifact upstream while this replays an edit to an artifact already there — and
            # widening one intent to mean both is how a policy stops being able to refuse either.
            engagement, enterprise = gui_state.get_both_roots()
            return MutationRequest(intent, ProposalWrite(engagement, enterprise))
        case "enterprise_discard":
            from src.infrastructure.git import enterprise_sync_state  # noqa: PLC0415

            enterprise = _enterprise_root()
            pending_remote = enterprise_sync_state.load(enterprise).is_pending()
            return MutationRequest(intent, DiscardWrite(enterprise, pending_remote=pending_remote))
        case _:
            return MutationRequest(intent, RepositoryWrite(_enterprise_root()))


def _enterprise_root():
    from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415

    root = gui_state.maybe_enterprise_root()
    if root is None:
        raise LookupError("Enterprise repository is not configured")
    return root
