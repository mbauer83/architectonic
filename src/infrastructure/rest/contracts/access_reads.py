"""What the administration reads of the access area answer: assignments, roles, sessions, client grants,
the history of policy activations and the deployment's configuration. Apart from `contracts.access`, which holds the
shapes the rest of the area shares."""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.access import DeactivatedResponse, GrantResponse, MaskCellResponse
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class AssignmentResponse(GrantResponse):
    """A role assignment in a list of them. `id` names the row and nothing else."""

    id: str
    #: Null while it grants; set while the engagement it is on is detached.
    deactivated: DeactivatedResponse | None


class AssignmentPageResponse(PageEnvelope):
    items: list[AssignmentResponse]


class RoleResponse(Closed):
    """A role an assignment may name. `shipped` is false for one the deployment's policy text defines."""

    id: str
    name: str
    shipped: bool


class RolePageResponse(PageEnvelope):
    items: list[RoleResponse]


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
    #: Whether an account may be created with a first password its creator chose (`auth.initial_password:
    #: allowed`); its holder must replace it at first login. Otherwise accounts are created without one.
    initial_password_allowed: bool
    #: Whether invitations and password resets are sent by e-mail; false where links are handed over.
    mail_configured: bool
    #: Whether MCP clients obtain tokens by OAuth here: allowed by the settings, and served over HTTPS.
    mcp_oauth: bool
    #: Null where nobody logs in through an identity provider.
    sso: DeploymentSingleSignOnResponse | None


class SessionResponse(Closed):
    """One browser the caller is logged in from. `id` names the session and is not its credential."""

    id: str
    created_at: int
    last_seen_at: int
    #: The session this request came in on.
    current: bool


class SessionListResponse(PageEnvelope):
    items: list[SessionResponse]


class ClientGrantResponse(Closed):
    """One approval of an MCP client, while what it issued can still be used. `id` names the grant and is
    not a credential."""

    id: str
    client_id: str
    #: The name the client was shown under when it was approved.
    client_name: str
    scopes: list[str]
    #: The one MCP address the grant is for.
    resource: str
    approved_at: int
    #: Until when the client can go on without being approved again.
    usable_until: int


class ClientGrantListResponse(PageEnvelope):
    items: list[ClientGrantResponse]


class AnyClientGrantResponse(ClientGrantResponse):
    """A grant in the administrator's list, with the account it acts for."""

    account_id: str
    account_login: str | None


class AnyClientGrantListResponse(PageEnvelope):
    items: list[AnyClientGrantResponse]


class AccountNameResponse(Closed):
    """What an account is called, and nothing else about it: what an administrator picks a subject from."""

    id: str
    login: str
    display_name: str | None


class AccountNamePageResponse(PageEnvelope):
    items: list[AccountNameResponse]


class IdentityChangeRecordResponse(Closed):
    """One change of who may do what. `kind` is the revocation journal's: `assignment-added`,
    `assignment-removed`, `membership-added`, `membership-removed`, `account-disabled`, `account-enabled`,
    `account-purged`, `token-revoked`, `client-grant-ended`, `password-link-issued`,
    `password-link-redeemed`, `administrator-recovered`, `restored`."""

    #: `assignment:<n>` for a row of the assignment history, `journal:<n>` for an entry of the journal.
    id: str
    at: int
    kind: str
    #: Who made it, where that is recorded: an account id, or what did it (`system`, an OS user).
    by: str | None
    #: What it is about, by opaque ids: `account`, `group`, `token`, `grant`; for a role `subject_kind`,
    #: `subject_id` and `role`.
    subject: dict[str, str]
    #: The place of a role given or taken: both null for the deployment. Null for every other kind.
    engagement: str | None
    space: str | None
    #: The end a role was given with.
    expires_at: int | None
    #: The batch the change was made in: every change of one list of `POST /admin/api/access/changes`
    #: shares it. Null for a change made alone.
    batch: str | None


class IdentityChangeRecordPageResponse(PageEnvelope):
    items: list[IdentityChangeRecordResponse]


class CellDecisionResponse(Closed):
    """One action on the cell asked about, and what decided it."""

    action: Literal["read", "write"]
    permitted: bool
    #: Why it is refused: `not_permitted`, `policy_error`, or `token_scope` where the credential does not
    #: reach it. Null where it is permitted.
    reason: str | None
    #: The policies that decided, by id — those that failed to evaluate, where one did.
    policies: list[str]
    #: The subject's roles that decided.
    grants: list[GrantResponse]


class AdministratorResponse(AccountNameResponse):
    """Someone who may give roles in the place asked about."""

    system_administrator: bool


class AccessExplanationResponse(Closed):
    """What one account may do in one place, and why. `decisions` answers for the kind asked about, one
    per action; `cells` is the grid of the place when no kind is asked about. The other is empty."""

    subject: AccountNameResponse
    engagement: str
    space: str | None
    kind: str | None
    decisions: list[CellDecisionResponse]
    cells: list[MaskCellResponse]
    #: The subject's roles that reach into the place: on it, on what holds it, or on a part of it.
    grants: list[GrantResponse]
    #: Who may give roles in the place: whom to ask.
    administered_by: list[AdministratorResponse]


class LinkValidityResponse(Closed):
    """How long one kind of password link stays usable from when it is issued, in `unit`."""

    unit: Literal["minutes", "hours"]
    #: In force: what a link issued now is given.
    value: int
    #: The deployment's setting: what holds where no system administrator stated another.
    setting: int
    #: The range a value is held to, here and in the settings.
    minimum: int
    maximum: int
    #: When, and by which account, the value in force was stated in place of the setting; null where it is
    #: the setting.
    changed_at: int | None
    changed_by: str | None


class PasswordLinkValidityResponse(Closed):
    """How long the links that set a password stay usable: one that resets a password, and one that
    invites a new account's holder to choose their first."""

    reset: LinkValidityResponse
    invitation: LinkValidityResponse


class AssuranceTransportResponse(Closed):
    """How far the assurance store is read where accounts are served over plain HTTP."""

    #: Whether the cap applies to this deployment now: accounts served over plain HTTP.
    applies: bool
    #: The most sensitive level served over plain HTTP: what a system administrator stated, else the default.
    level: str
    #: What holds where no system administrator stated a level.
    default: str
    #: When, and by which account, the level in force was stated; null where it is the default.
    changed_at: int | None
    changed_by: str | None
