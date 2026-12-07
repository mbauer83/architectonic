"""Policy actions for the access surface: logging in and out, one's own state and one's own tokens.

Each acts on the deployment. What a caller may do to *their own* session and tokens is decided by the
operation itself (it only ever touches the caller's); these rows say only that the operation exists, which
action group it is, and — for the administration of other people's access — that it is `administer`.
"""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    Operation(
        "access_read_state", "read", r.deployment, "artifact_query_caller_access",
        before_password_change=True, cost="light",
    ),
    # Why one may or may not do something in a place: open to anyone logged in about themselves. About
    # another account, the operation itself holds the caller to administering the place.
    Operation("access_read_explanation", "read", r.deployment, self_service=True, cost="light"),
    # Self-service as well as public: someone already logged in may log in again, as another account.
    Operation(
        "access_open_session", "write", r.deployment, self_service=True, before_password_change=True, cost="light",
    ),
    Operation(
        "access_close_session", "write", r.deployment, self_service=True, before_password_change=True, cost="light",
    ),
    # One's own sessions, from a session: a token must not see where its owner is logged in, nor log them out.
    Operation("access_update_own_profile", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_list_sessions", "read", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_end_session", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_end_other_sessions", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_list_tokens", "read", r.deployment, cost="light"),
    Operation("access_read_token_client_configuration", "read", r.deployment, cost="light"),
    Operation("access_create_token", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_revoke_token", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation(
        "access_acknowledge_token_addresses", "write", r.deployment, session_only=True, self_service=True,
        cost="light",
    ),
    Operation("access_list_all_tokens", "administer", r.deployment, cost="light"),
    Operation("access_revoke_any_token", "administer", r.deployment, cost="light"),
    # One's own grants to MCP clients, from a session: a client acting by a token must not read or end
    # what its owner allowed other clients.
    Operation("access_list_client_grants", "read", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_end_client_grant", "write", r.deployment, session_only=True, self_service=True, cost="light"),
    Operation("access_list_all_client_grants", "administer", r.deployment, cost="light"),
    Operation("access_end_any_client_grant", "administer", r.deployment, cost="light"),
    Operation(
        "access_replace_password", "write", r.deployment, session_only=True, self_service=True,
        before_password_change=True,
        cost="light",
    ),
    Operation("access_list_accounts", "administer", r.deployment, cost="light"),
    # What the accounts are called, and nothing else: read by whoever administers the place addressed, who
    # gives its roles to accounts.
    Operation("access_list_account_names", "administer", r.repository(), cost="light"),
    Operation("access_create_account", "administer", r.deployment, cost="light"),
    Operation("access_update_account", "administer", r.deployment, cost="light"),
    # Session only: a link is a credential for somebody else's account, and a token must not make one.
    Operation("access_create_password_link", "administer", r.deployment, session_only=True, cost="light"),
    # How long those links stay usable: the deployment's, so a system administrator's.
    Operation("access_read_password_link_validity", "administer", r.deployment, cost="light"),
    Operation("access_replace_password_link_validity", "administer", r.deployment, cost="light"),
    # How far the assurance store is read over plain HTTP: the deployment's, so a system administrator's.
    Operation("access_read_assurance_transport", "administer", r.deployment, cost="light"),
    Operation("access_replace_assurance_transport", "administer", r.deployment, cost="light"),
    # Public, and open to someone logged in as well, as logging in is.
    Operation("access_create_password_reset", "write", r.deployment, self_service=True, cost="light"),
    Operation("access_read_password_link", "read", r.deployment, self_service=True, cost="light"),
    Operation("access_replace_password_by_link", "write", r.deployment, self_service=True, cost="light"),
    # Roles on the engagement this address serves are an engagement admin's to give; roles on the whole
    # deployment are a system administrator's.
    Operation("access_assign_engagement_role", "administer", r.repository(), cost="light"),
    Operation("access_remove_engagement_role", "administer", r.repository(), cost="light"),
    Operation("access_assign_deployment_role", "administer", r.deployment, cost="light"),
    Operation("access_remove_deployment_role", "administer", r.deployment, cost="light"),
    Operation("access_list_account_grants", "administer", r.deployment, cost="light"),
    # Read by whoever administers the engagement this address serves; which rows they are shown is the
    # operation's own to hold to the places they administer.
    # A list of the changes the single operations make. This says only that the caller administers the
    # engagement addressed; each change in the list is decided as the operation it is.
    Operation("access_make_identity_changes", "administer", r.repository(), cost="light"),
    # The history of those changes; which of them a reader is shown is held to the places they administer.
    Operation("access_list_identity_changes", "administer", r.repository(), cost="light"),
    Operation("access_list_assignments", "administer", r.repository(), cost="light"),
    Operation("access_list_roles", "administer", r.repository(), cost="light"),
    Operation("access_list_decisions", "administer", r.deployment, cost="light"),
    Operation("access_list_read_counts", "administer", r.deployment, cost="light"),
    # The engagements the deployment serves: a system administrator's to attach and detach, from a
    # session — an attach clones with the deployment's machine account.
    Operation("access_list_engagements", "administer", r.deployment, cost="light"),
    Operation("access_attach_engagement", "administer", r.deployment, session_only=True, cost="light"),
    Operation("access_detach_engagement", "administer", r.deployment, session_only=True, cost="light"),
    Operation("access_review_engagement_upgrade", "administer", r.deployment, cost="light"),
    Operation("access_upgrade_engagement", "administer", r.deployment, session_only=True, cost="light"),
    Operation("access_list_spaces", "administer", r.deployment, cost="light"),
    Operation("access_create_space", "administer", r.deployment, cost="light"),
    Operation("access_update_space", "administer", r.deployment, cost="light"),
    Operation("access_delete_space", "administer", r.deployment, cost="light"),
    Operation("access_list_groups", "administer", r.repository(), cost="light"),
    Operation("access_create_group", "administer", r.repository(), cost="light"),
    Operation("access_update_group", "administer", r.repository(), cost="light"),
    Operation("access_delete_group", "administer", r.repository(), cost="light"),
    Operation("access_add_group_member", "administer", r.repository(), cost="light"),
    Operation("access_remove_group_member", "administer", r.repository(), cost="light"),
    Operation("access_open_single_sign_on", "read", r.deployment, self_service=True, cost="light"),
    Operation("access_complete_single_sign_on", "read", r.deployment, self_service=True, cost="light"),
    Operation("access_read_single_sign_on", "administer", r.deployment, cost="light"),
    Operation("access_read_deployment", "administer", r.deployment, cost="light"),
    Operation(
        "access_read_oauth_authorization", "read", r.deployment, session_only=True, self_service=True, cost="light",
    ),
    Operation(
        "access_replace_oauth_authorization", "write", r.deployment, session_only=True, self_service=True, cost="light",
    ),
    Operation("access_read_policy_set", "administer", r.deployment, cost="light"),
    Operation("access_preview_policy_set", "administer", r.deployment, cost="light"),
    Operation("access_list_policy_activations", "administer", r.deployment, cost="light"),
    Operation("access_read_policy_activation", "administer", r.deployment, cost="light"),
    Operation("access_replace_policy_set", "administer", r.deployment, cost="light"),
)
