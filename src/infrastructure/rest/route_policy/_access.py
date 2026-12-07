"""Canonical route policy for the access surface: the session, one's own state, one's own tokens.

Logging in and reading the access state are `public`: they are how a request without a principal gets one,
and what the login page reads to say how the deployment is reached. The steps of signing in are `sign_in` as
well, and counted when nobody asks them; the reads the login page makes are not. Everything here is
`no-store` — the default — because every answer is about the caller.
"""

from __future__ import annotations

from src.application.response_contract import EXPORT, ITEM, PAGE
from src.infrastructure.rest.route_policy._types import BODYLESS, MEDIA, TYPED, RouteRow

#: A login carries a name and a password and nothing else.
_LOGIN_BODY_BYTES = 8 * 1024
#: A space names what it holds: a few hundred content groups at the outside.
_SPACE_BODY_BYTES = 256 * 1024
#: A token request names a few engagements and spaces.
_TOKEN_BODY_BYTES = 64 * 1024
_GRANT = ("subject_kind", "subject_id", "role")
#: A deployment's own policies are a page or two of text.
_POLICY_BODY_BYTES = 256 * 1024

ACCESS_ROWS: tuple[RouteRow, ...] = (
    RouteRow("GET", "/api/access/me", "singleton", "access_read_state", TYPED, gate="public", response=ITEM),
    RouteRow("GET", "/api/access/explanation", "singleton", "access_read_explanation", TYPED, response=ITEM),
    # The two addresses of a single sign-on are GETs because a browser is redirected to them, and neither
    # answers a document for a client to decode: one redirects to the provider, the other is the page that
    # takes the browser on. The second starts a session; what admits it is the attempt cookie and the
    # state, not the method.
    RouteRow(
        "GET", "/api/access/sso/login", "singleton", "access_open_single_sign_on", MEDIA, gate="public",
        sign_in=True, response=EXPORT,
    ),
    RouteRow(
        "GET", "/api/access/sso/callback", "singleton", "access_complete_single_sign_on", MEDIA, gate="public",
        sign_in=True, response=EXPORT,
    ),
    RouteRow("GET", "/admin/api/access/sso", "singleton", "access_read_single_sign_on", TYPED, response=ITEM),
    RouteRow("GET", "/admin/api/access/deployment", "singleton", "access_read_deployment", TYPED, response=ITEM),
    RouteRow(
        "GET", "/admin/api/access/password-link-validity", "singleton", "access_read_password_link_validity",
        TYPED, response=ITEM,
    ),
    RouteRow(
        "PUT", "/admin/api/access/password-link-validity", "singleton", "access_replace_password_link_validity",
        TYPED, mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "GET", "/admin/api/access/assurance-transport", "singleton", "access_read_assurance_transport",
        TYPED, response=ITEM,
    ),
    RouteRow(
        "PUT", "/admin/api/access/assurance-transport", "singleton", "access_replace_assurance_transport",
        TYPED, mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "GET", "/api/access/oauth/authorizations/{request_id}", "detail", "access_read_oauth_authorization", TYPED,
        identity_parameters=("request_id",), response=ITEM,
    ),
    RouteRow(
        "PUT", "/api/access/oauth/authorizations/{request_id}", "detail", "access_replace_oauth_authorization",
        TYPED, identity_parameters=("request_id",), mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "POST", "/api/access/session", "singleton", "access_open_session", TYPED,
        mutation_domain="identity", gate="public", sign_in=True, max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/api/access/session", "singleton", "access_close_session", BODYLESS, mutation_domain="identity",
    ),
    RouteRow(
        "PATCH", "/api/access/me", "singleton", "access_update_own_profile", TYPED,
        mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow("GET", "/api/access/sessions", "collection", "access_list_sessions", TYPED, response=PAGE),
    RouteRow(
        "DELETE", "/api/access/sessions/{session_id}", "detail", "access_end_session", BODYLESS,
        identity_parameters=("session_id",), mutation_domain="identity",
    ),
    RouteRow(
        "DELETE", "/api/access/sessions", "collection", "access_end_other_sessions", BODYLESS,
        mutation_domain="identity",
    ),
    RouteRow("GET", "/api/access/tokens", "collection", "access_list_tokens", TYPED, response=PAGE),
    RouteRow(
        "POST", "/api/access/tokens", "collection", "access_create_token", TYPED,
        mutation_domain="identity", max_body_bytes=_TOKEN_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/api/access/tokens/{token_id}", "detail", "access_revoke_token", BODYLESS,
        identity_parameters=("token_id",), mutation_domain="identity",
    ),
    RouteRow(
        "GET", "/api/access/tokens/{token_id}/client-configuration", "subresource",
        "access_read_token_client_configuration", TYPED, identity_parameters=("token_id",), response=ITEM,
    ),
    # Idempotent: the owner has seen the token's addresses. A relation asserted, so a PUT with no body.
    RouteRow(
        "PUT", "/api/access/tokens/{token_id}/addresses-seen", "subresource",
        "access_acknowledge_token_addresses", BODYLESS,
        identity_parameters=("token_id",), mutation_domain="identity",
    ),
    RouteRow("GET", "/admin/api/access/tokens", "collection", "access_list_all_tokens", TYPED, response=PAGE),
    RouteRow(
        "DELETE", "/admin/api/access/tokens/{token_id}", "detail", "access_revoke_any_token", BODYLESS,
        identity_parameters=("token_id",), mutation_domain="identity",
    ),
    RouteRow("GET", "/api/access/oauth/grants", "collection", "access_list_client_grants", TYPED, response=PAGE),
    RouteRow(
        "DELETE", "/api/access/oauth/grants/{grant_id}", "detail", "access_end_client_grant", BODYLESS,
        identity_parameters=("grant_id",), mutation_domain="identity",
    ),
    RouteRow(
        "GET", "/admin/api/access/oauth/grants", "collection", "access_list_all_client_grants", TYPED,
        response=PAGE,
    ),
    RouteRow(
        "DELETE", "/admin/api/access/oauth/grants/{grant_id}", "detail", "access_end_any_client_grant", BODYLESS,
        identity_parameters=("grant_id",), mutation_domain="identity",
    ),
    RouteRow(
        "PUT", "/api/access/password", "singleton", "access_replace_password", BODYLESS,
        mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow("GET", "/admin/api/access/accounts", "collection", "access_list_accounts", TYPED, response=PAGE),
    RouteRow(
        "GET", "/admin/api/access/account-names", "collection", "access_list_account_names", TYPED, response=PAGE,
    ),
    RouteRow(
        "POST", "/admin/api/access/accounts", "collection", "access_create_account", TYPED,
        mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "PATCH", "/admin/api/access/accounts/{account_id}", "detail", "access_update_account", TYPED,
        identity_parameters=("account_id",), mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow("GET", "/admin/api/access/assignments", "collection", "access_list_assignments", TYPED, response=PAGE),
    RouteRow(
        "POST", "/admin/api/access/changes", "collection", "access_make_identity_changes", TYPED,
        mutation_domain="identity", max_body_bytes=_SPACE_BODY_BYTES,
    ),
    RouteRow(
        "GET", "/admin/api/access/changes", "collection", "access_list_identity_changes", TYPED, response=PAGE,
    ),
    RouteRow("GET", "/admin/api/access/roles", "collection", "access_list_roles", TYPED, response=PAGE),
    RouteRow("GET", "/admin/api/access/decisions", "collection", "access_list_decisions", TYPED, response=PAGE),
    RouteRow("GET", "/admin/api/access/read-counts", "collection", "access_list_read_counts", TYPED, response=PAGE),
    RouteRow("GET", "/admin/api/engagements", "collection", "access_list_engagements", TYPED, response=PAGE),
    RouteRow(
        "POST", "/admin/api/engagements", "collection", "access_attach_engagement", TYPED,
        mutation_domain="deployment", max_body_bytes=_TOKEN_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/admin/api/engagements/{name}", "detail", "access_detach_engagement", BODYLESS,
        identity_parameters=("name",), mutation_domain="deployment",
    ),
    RouteRow(
        "GET", "/admin/api/engagements/{name}/upgrade", "subresource", "access_review_engagement_upgrade", TYPED,
        identity_parameters=("name",), response=ITEM,
    ),
    RouteRow(
        "POST", "/admin/api/engagements/{name}/upgrade", "subresource", "access_upgrade_engagement", TYPED,
        identity_parameters=("name",), mutation_domain="deployment", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow("GET", "/admin/api/spaces", "collection", "access_list_spaces", TYPED, response=PAGE),
    RouteRow(
        "POST", "/admin/api/spaces", "collection", "access_create_space", TYPED,
        mutation_domain="identity", max_body_bytes=_SPACE_BODY_BYTES,
    ),
    RouteRow(
        "PATCH", "/admin/api/spaces/{space_id}", "detail", "access_update_space", TYPED,
        identity_parameters=("space_id",), mutation_domain="identity", max_body_bytes=_SPACE_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/admin/api/spaces/{space_id}", "detail", "access_delete_space", BODYLESS,
        identity_parameters=("space_id",), mutation_domain="identity",
    ),
    RouteRow("GET", "/admin/api/access/groups", "collection", "access_list_groups", TYPED, response=PAGE),
    RouteRow(
        "POST", "/admin/api/access/groups", "collection", "access_create_group", TYPED,
        mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "PATCH", "/admin/api/access/groups/{group_id}", "detail", "access_update_group", TYPED,
        identity_parameters=("group_id",), mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/admin/api/access/groups/{group_id}", "detail", "access_delete_group", BODYLESS,
        identity_parameters=("group_id",), mutation_domain="identity",
    ),
    RouteRow(
        "PUT", "/admin/api/access/groups/{group_id}/members/{account_id}", "detail", "access_add_group_member",
        BODYLESS, identity_parameters=("group_id", "account_id"), mutation_domain="identity",
    ),
    RouteRow(
        "DELETE", "/admin/api/access/groups/{group_id}/members/{account_id}", "detail",
        "access_remove_group_member", BODYLESS, identity_parameters=("group_id", "account_id"),
        mutation_domain="identity",
    ),
    RouteRow("GET", "/admin/api/access/policy-set", "singleton", "access_read_policy_set", TYPED, response=ITEM),
    RouteRow(
        "GET", "/admin/api/access/policy-set/activations", "collection", "access_list_policy_activations", TYPED,
        response=PAGE,
    ),
    RouteRow(
        "GET", "/admin/api/access/policy-set/activations/{activation_id}", "detail", "access_read_policy_activation",
        TYPED, identity_parameters=("activation_id",), response=ITEM,
    ),
    RouteRow(
        "POST", "/admin/api/access/policy-set/preview", "operation", "access_preview_policy_set", TYPED,
        max_body_bytes=_POLICY_BODY_BYTES, response=ITEM,
    ),
    RouteRow(
        "PUT", "/admin/api/access/policy-set", "singleton", "access_replace_policy_set", TYPED,
        mutation_domain="identity", max_body_bytes=_POLICY_BODY_BYTES,
    ),
    RouteRow(
        "GET", "/admin/api/access/accounts/{account_id}/grants", "subresource", "access_list_account_grants",
        TYPED, identity_parameters=("account_id",), response=ITEM,
    ),
    RouteRow(
        "PUT", "/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", "detail",
        "access_assign_engagement_role", BODYLESS, identity_parameters=_GRANT, mutation_domain="identity",
    ),
    RouteRow(
        "DELETE", "/admin/api/access/engagement-roles/{subject_kind}/{subject_id}/{role}", "detail",
        "access_remove_engagement_role", BODYLESS, identity_parameters=_GRANT, mutation_domain="identity",
    ),
    RouteRow(
        "PUT", "/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", "detail",
        "access_assign_deployment_role", BODYLESS, identity_parameters=_GRANT, mutation_domain="identity",
    ),
    RouteRow(
        "DELETE", "/admin/api/access/deployment-roles/{subject_kind}/{subject_id}/{role}", "detail",
        "access_remove_deployment_role", BODYLESS, identity_parameters=_GRANT, mutation_domain="identity",
    ),
    # An administrator causes a link to exist; the account's holder sets the password with it.
    RouteRow(
        "POST", "/admin/api/access/accounts/{account_id}/password-links", "subresource",
        "access_create_password_link", TYPED,
        identity_parameters=("account_id",), mutation_domain="identity", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    # The three below are how someone without a password gets one, so none of them can need a principal.
    RouteRow(
        "POST", "/api/access/password-resets", "collection", "access_create_password_reset", TYPED,
        mutation_domain="identity", gate="public", sign_in=True, max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "GET", "/api/access/password-link", "singleton", "access_read_password_link", TYPED, gate="public",
        response=ITEM,
    ),
    RouteRow(
        "PUT", "/api/access/password-link", "singleton", "access_replace_password_by_link", BODYLESS,
        mutation_domain="identity", gate="public", sign_in=True, max_body_bytes=_LOGIN_BODY_BYTES,
    ),
)
