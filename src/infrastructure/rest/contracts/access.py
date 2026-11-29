"""Response contracts for the access surface: who the caller is, and how the deployment is reached."""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class AccessPrincipalResponse(Closed):
    """The caller. `login` and `display_name` are null for the single local user, who has no account."""

    id: str
    login: str | None
    display_name: str | None
    #: Whether the caller administers the deployment.
    system_administrator: bool
    #: What carried the caller: a browser session, a personal access token, or nothing (single-user mode).
    credential: Literal["session", "token", "implicit"]
    #: The account's password was chosen by whoever created it. Until its holder replaces it, the session
    #: may read this state, replace the password and log out, and nothing else.
    password_change_required: bool


class AccessNoticeResponse(Closed):
    """Something every system administrator is told at their next login, such as a local recovery of one."""

    at: int
    kind: str
    detail: str


class MaskCellResponse(Closed):
    """What the caller may do with one kind of artifact in one place. `space` is null for the repository
    as a whole; `type` is empty for every type of the kind."""

    repository: str
    space: str | None
    kind: str
    type: str
    read: bool
    write: bool


class ScopeMaskResponse(Closed):
    """What the caller may read and write, cell by cell — what a page hides and disables by.

    A cell that is absent is not permitted. `version` changes whenever the answer may have: a client
    holding another version reads this again.
    """

    version: str
    cells: list[MaskCellResponse]


class SingleSignOnOfferResponse(Closed):
    """That the login page offers single sign-on, and what it calls it."""

    label: str
    #: False where only the break-glass accounts log in with a password.
    password_login_for_everyone: bool


class AccessStateResponse(Closed):
    """How this deployment is reached and who the caller is.

    Readable without logging in, because the login page needs `mode` and `transport` before anyone has:
    under `http` it says that the connection is not encrypted.
    """

    mode: Literal["none", "required"]
    transport: Literal["http", "https"]
    authenticated: bool
    principal: AccessPrincipalResponse | None
    #: The address the server observes this request to come from; what a client-network rule is checked on.
    client_address: str | None
    notices: list[AccessNoticeResponse]
    #: Null until the caller is known.
    mask: ScopeMaskResponse | None
    #: The identity provider a reader may log in through; null where there is none.
    sso: SingleSignOnOfferResponse | None
    #: The engagements this backend serves that the caller reads something of, by the name their addresses
    #: carry (`/e/<name>/…`). Empty until the caller is known. One the caller reads nothing of is not
    #: listed, and its address answers as an address of nothing does.
    engagements: list[str]
    #: The roles the caller holds, themselves and through their groups: what the mask follows from. Null
    #: until the caller is known, and on a backend without accounts, where there are none to hold.
    grants: OwnGrantsResponse | None
    #: The engagement this answer is about — whose mask it carries. Null where the address named none and
    #: there is not exactly one.
    engagement: str | None


class TokenScopeResponse(Closed):
    """What a personal access token may reach, under its owner's own access."""

    engagements: list[str]
    write: bool
    #: Empty means every space of the token's engagements.
    spaces: list[str]
    assurance: bool
    destructive: bool


class TokenAddressResponse(Closed):
    """One address a token was used from. `flagged` until its owner has seen that it was a new one."""

    address: str
    first_seen_at: int
    flagged: bool


class TokenResponse(Closed):
    """A personal access token as its owner sees it. The token's text is not part of it: it is shown once."""

    id: str
    name: str
    scope: TokenScopeResponse
    created_at: int
    expires_at: int
    revoked_at: int | None
    last_used_at: int | None
    last_address: str | None
    used_from_a_new_address: bool
    addresses: list[TokenAddressResponse]


class TokenListResponse(PageEnvelope):
    items: list[TokenResponse]


class SessionResponse(Closed):
    """One browser the caller is logged in from. `id` names the session and is not its credential."""

    id: str
    created_at: int
    last_seen_at: int
    #: The session this request came in on.
    current: bool


class SessionListResponse(PageEnvelope):
    items: list[SessionResponse]


class MintedTokenResponse(Closed):
    """A new token. `token` is the credential itself and is returned here and never again."""

    token: str
    record: TokenResponse


class OwnedTokenResponse(TokenResponse):
    """A token as a system administrator sees it: with the account it belongs to."""

    owner_id: str
    owner_login: str | None


class AllTokensResponse(PageEnvelope):
    items: list[OwnedTokenResponse]


class AccountResponse(Closed):
    """An account as a system administrator sees it. `login`, `display_name` and `email` are null once purged."""

    id: str
    login: str | None
    display_name: str | None
    email: str | None
    state: Literal["active", "disabled", "purged"]
    #: `provider`: the account was created by a login through the identity provider and logs in there. It
    #: has no password here, and none can be set, sent or reset. `local`: it logs in with a password.
    origin: Literal["local", "provider"]
    #: The issuer of that identity provider; null for a local account.
    provider: str | None
    system_administrator: bool
    created_at: int
    disabled_at: int | None
    expires_at: int | None


class PasswordLinkIssuedResponse(Closed):
    """A link by which an account's holder sets their password, and how it reached them.

    `delivery` is `sent` where the deployment's mail server took the message, `not_sent` where it did not
    (`reason` says why; asking again sends a new link), and `shown` where the deployment sends no mail:
    `link` then carries the link, this once, for the administrator to pass on. It is null otherwise.
    """

    kind: Literal["invite", "reset"]
    expires_at: int
    delivery: Literal["sent", "not_sent", "shown"]
    reason: str | None
    link: str | None


class PasswordResetRequestedResponse(Closed):
    """The answer to asking for a reset. It is about the deployment and never about the name asked for:
    `mail` where the deployment sends reset links by e-mail, `none` where it sends none and a password is
    reset by asking an administrator."""

    delivery: Literal["mail", "none"]


class PasswordLinkResponse(Closed):
    """Whose password a usable link sets."""

    kind: Literal["invite", "reset"]
    login: str


class AccountListResponse(PageEnvelope):
    items: list[AccountResponse]


class ClientSnippetResponse(Closed):
    """One piece of ready-made client configuration. It never contains a token."""

    id: str
    title: str
    language: str
    text: str


class ClientConfigurationResponse(Closed):
    snippets: list[ClientSnippetResponse]


class GrantResponse(Closed):
    """One role held on one scope. `engagement` and `space` both null is the whole deployment."""

    subject_kind: Literal["account", "group"]
    subject_id: str
    role: str
    engagement: str | None
    space: str | None
    expires_at: int | None


class AssignmentResponse(GrantResponse):
    """A role assignment in a list of them. `id` names the row and nothing else."""

    id: str


class AssignmentPageResponse(PageEnvelope):
    items: list[AssignmentResponse]


class RoleResponse(Closed):
    """A role an assignment may name. `shipped` is false for one the deployment's policy text defines."""

    id: str
    name: str
    shipped: bool


class RolePageResponse(PageEnvelope):
    items: list[RoleResponse]


class OwnGrantsResponse(Closed):
    """The roles an account holds, as it is shown them itself."""

    direct: list[GrantResponse]
    through_groups: list[GrantResponse]


class HeldTokenResponse(Closed):
    """A working token of the account: a way to act as it, within the token's own scope."""

    id: str
    name: str
    scope: TokenScopeResponse
    expires_at: int


class AccountGrantsResponse(Closed):
    """Everything through which one account reaches anything."""

    system_administrator: bool
    direct: list[GrantResponse]
    through_groups: list[GrantResponse]
    groups: list[str]
    tokens: list[HeldTokenResponse]


class DecisionResponse(Closed):
    """One recorded decision: a write, an administration, or a refusal of anything."""

    at: int
    principal_id: str
    token_id: str | None
    #: The account's login and the token's name as they are now; null once purged or gone.
    principal_login: str | None
    token_name: str | None
    operation_id: str
    action: str
    resource: str
    outcome: Literal["allow", "deny"]
    reason: str | None
    determining: list[str]


class ReadCountResponse(Closed):
    """How many reads one principal was allowed on one resource during one day (UTC)."""

    day: int
    principal_id: str
    resource: str
    count: int


class DecisionPageResponse(Closed):
    """A page of the decision log, newest first. ``next_cursor`` is null on the last page; ``total``
    counts every decision the log holds."""

    items: list[DecisionResponse]
    next_cursor: str | None
    total: int


class ReadCountPageResponse(Closed):
    """A page of the allowed reads of the days asked for, counted per day, principal and resource:
    newest day first. ``next_cursor`` is null on the last page; ``total`` counts every row of those days."""

    items: list[ReadCountResponse]
    next_cursor: str | None
    total: int


class HeldBackCellResponse(Closed):
    """A place where the active set answers more than when it was activated, after a change nobody made
    to it. Denied to everyone until the set is activated again."""

    repository: str
    space: str | None
    kind: str
    type: str
    action: Literal["read", "write"]


class PolicySetResponse(Closed):
    """The deployment's own policies as they are in force, beside the shipped ones."""

    policies: str
    #: Null for a set nobody activated.
    activated_at: int | None
    #: The account that activated it; `system` for the shipped set taken up at first start.
    activated_by: str | None
    #: Changes whenever what is answered may: the policies, the schema, the engine, or what is held back.
    activation_id: str
    engine_version: str
    awaiting_reactivation: list[HeldBackCellResponse]
    #: Every role an assignment may name: the shipped ones and those this text defines.
    roles: list[str]


class PolicyActivationResponse(Closed):
    """One time a policy set was put in force. `id` counts activations from the first."""

    id: str
    at: int
    #: The account that activated it; `system` for the shipped set taken up at first start.
    by: str
    policy_digest: str
    engine_version: str
    #: How many cells were held back under it when it was last compared.
    held_back: int
    #: The one in force now.
    in_force: bool


class PolicyActivationPageResponse(PageEnvelope):
    items: list[PolicyActivationResponse]


class PolicyActivationTextResponse(PolicyActivationResponse):
    """An activation with the policy text it put in force."""

    policies: str


class GroupMemberResponse(Closed):
    account_id: str
    #: When the membership ends by itself; null where it has no end.
    expires_at: int | None


class GroupResponse(Closed):
    """A group: a subject roles are given to, and the accounts that hold them through it."""

    id: str
    name: str
    scope: Literal["deployment", "engagement"]
    #: The engagement an engagement's group belongs to; null for a deployment group.
    engagement: str | None
    members: list[GroupMemberResponse]
    #: Every scope the group holds a role on: `deployment`, `engagement:<name>` or `space:<name>/<space>`.
    holds_roles_on: list[str]


class GroupPageResponse(Closed):
    """A page of groups by name. ``next_cursor`` is null on the last page."""

    items: list[GroupResponse]
    next_cursor: str | None
    total: int


class SpaceMemberResponse(Closed):
    """What a space holds: one content group of an engagement, or the whole of an engagement."""

    engagement: str
    #: The kind of artifact the group files — `entity` (with its relations), `diagram` or `document`.
    #: Null, with `group`, where the space holds the engagement whole.
    kind: Literal["entity", "diagram", "document"] | None
    group: str | None


class SpaceResponse(Closed):
    """A space: a named part of the deployment's content that roles are given on."""

    id: str
    #: What role assignments and policies name; unique in the deployment.
    name: str
    description: str
    members: list[SpaceMemberResponse]
    #: How many role assignments name the space. While it is not zero the space keeps its name and stays.
    roles_assigned: int


class SpacePageResponse(Closed):
    """A page of spaces by name. ``next_cursor`` is null on the last page."""

    items: list[SpaceResponse]
    next_cursor: str | None
    total: int


class SingleSignOnStateResponse(Closed):
    """The identity provider in use and the clocks. For system administrators."""

    configured: bool
    issuer: str | None
    #: The clock difference tolerated when an ID token's validity is checked.
    leeway_seconds: int
    #: This server's clock, in POSIX seconds.
    server_time: int
    #: This server's clock minus the provider's; null where the provider cannot be reached.
    clock_offset_seconds: float | None
    password_login: Literal["everyone", "break_glass"]


class DeploymentSingleSignOnResponse(Closed):
    issuer: str
    label: str
    leeway_seconds: int


class DeploymentAccessResponse(Closed):
    """How this deployment is configured to be reached, as its settings state it. No secret is part of
    it: not a client secret, not a mail password, not a key."""

    mode: Literal["none", "required"]
    transport: Literal["http", "https"]
    #: The address a browser reaches the deployment by; null where none is stated.
    public_origin: str | None
    #: Address ranges logins and tokens are accepted from; empty accepts any address.
    client_networks: list[str]
    #: Peers whose forwarded client address is believed, and the header they state it in.
    trusted_proxies: list[str]
    client_address_header: str
    session_idle_seconds: int
    session_absolute_seconds: int
    login_failure_limit: int
    login_lock_seconds: int
    token_default_days: int
    token_max_days: int
    password_login: Literal["everyone", "break_glass"]
    #: Whether invitations and password resets are sent by e-mail; false where links are handed over.
    mail_configured: bool
    #: Whether MCP clients obtain tokens by OAuth here: allowed by the settings, and served over HTTPS.
    mcp_oauth: bool
    #: Null where nobody logs in through an identity provider.
    sso: DeploymentSingleSignOnResponse | None


class OAuthAuthorizationResponse(Closed):
    """What an MCP client asks to be allowed, as the user is shown it before answering."""

    client_name: str
    client_id: str
    #: Where the answer is sent. Shown to the user: it is what tells one client from an imitation of it.
    redirect_host: str
    #: The answer goes to a program on the user's own machine, whichever is listening there.
    to_this_machine_only: bool
    #: The MCP address the client would be allowed to use.
    resource: str
    scopes: list[str]


class OAuthAnswerResponse(Closed):
    """Where the browser goes with the user's answer."""

    redirect_to: str


class MaskChangeResponse(Closed):
    """One subject gaining or losing one action in one place."""

    #: An account, or a kind of subject every deployment has: a system administrator, an account with no role, a holder
    #: of a role.
    subject: str
    repository: str
    space: str | None
    kind: str
    type: str
    action: Literal["read", "write"]


class IdentityChangePreviewResponse(Closed):
    """What a change of identity would change in what accounts may read and write, had it been made.

    Answered in place of the change where it is asked with `preview=true`; nothing was changed. `subject`
    is an account's id. `gained` and `lost` hold at most 500 entries each; the totals count all of them.
    """

    gained: list[MaskChangeResponse]
    lost: list[MaskChangeResponse]
    gained_total: int
    lost_total: int
    #: Names exactly this outcome of exactly this change.
    digest: str


class AccountChangedResponse(AccountResponse):
    """An account after a change — or, asked with `preview=true`, as it still is, with what the change
    would have done."""

    #: Null for a change that was made.
    would_change: IdentityChangePreviewResponse | None


class PolicyPreviewResponse(Closed):
    """What activating a policy set would change, and why it could not be activated.

    `gained` and `lost` hold at most 500 entries each; the totals count all of them.
    """

    problems: list[str]
    gained: list[MaskChangeResponse]
    lost: list[MaskChangeResponse]
    gained_total: int
    lost_total: int
    #: Names exactly this change. Sent back with the activation, it holds the activation to what was shown.
    digest: str
