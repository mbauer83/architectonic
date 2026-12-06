"""What the identity store holds, as the use cases read and write it.

Times are POSIX seconds from the one clock (`src.domain.clock`), compared on the server only.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from src.domain.identity.principal import PrincipalId
from src.domain.identity.token_scope import TokenScope

AccountState = Literal["active", "disabled", "purged"]
GroupScope = Literal["deployment", "engagement"]
MembershipSource = Literal["local", "provider"]
SubjectKind = Literal["account", "group"]

#: The one role stage 1 assigns: administration of the deployment itself.
SYSTEM_ADMINISTRATOR = "system-administrator"
#: The resource a deployment-wide assignment is made on.
DEPLOYMENT = "deployment"


@dataclass(frozen=True, slots=True)
class StoreMeta:
    """The store instance and how far its authority has moved.

    `epoch` is random per store instance and replaced when a backup is restored; `generation` rises with
    every change to who may do what. Together they never repeat, which is what a cache keyed on them needs.
    """

    epoch: str
    generation: int


@dataclass(frozen=True, slots=True)
class Account:
    id: PrincipalId
    #: The name the account logs in with; None once the account's personal data has been purged.
    login: str | None
    display_name: str | None
    email: str | None
    password_hash: str | None
    state: AccountState
    created_at: int
    disabled_at: int | None = None
    expires_at: int | None = None

    def usable_at(self, now: int) -> bool:
        return self.state == "active" and (self.expires_at is None or now < self.expires_at)


LinkKind = Literal["invite", "reset"]


@dataclass(frozen=True, slots=True)
class PasswordLink:
    """A single-use way for an account's holder to set their own password: an invitation to a new account
    or a reset of an existing one. The secret is in the link and nowhere else; the store keeps its keyed
    hash."""

    id: str
    principal_id: PrincipalId
    kind: LinkKind
    created_at: int
    expires_at: int
    #: Who asked for it: an administrator's id, or `self` where the holder asked from the login page.
    created_by: str
    used_at: int | None = None

    def usable_at(self, now: int) -> bool:
        return self.used_at is None and now < self.expires_at


@dataclass(frozen=True, slots=True)
class AttachedEngagement:
    """An engagement a system administrator attached to the running deployment: served from the next
    request on, and again at every start, until it is detached."""

    name: str
    #: The source as it was stated and checked: a git address with its branch, or a folder.
    source: str
    #: Where its repository is, relative to the engagements directory.
    folder: str
    #: Attached needing an upgrade: served, and written by nobody until the upgrade is accepted.
    read_only: bool
    #: The digest of the check the attachment was held to.
    digest: str
    attached_at: int
    attached_by: PrincipalId


@dataclass(frozen=True, slots=True)
class LinkValidityChanged:
    """How long links of one kind stay usable, as a system administrator stated it in place of the
    deployment's setting."""

    kind: LinkKind
    seconds: int
    changed_at: int
    changed_by: PrincipalId


@dataclass(frozen=True, slots=True)
class AssuranceTransportCapStated:
    """The most sensitive level the assurance store serves over plain HTTP, as a system administrator stated
    it in place of the default, TLP:GREEN — with who stated it and when, which a settings file cannot say."""

    level: str
    changed_at: int
    changed_by: PrincipalId


@dataclass(frozen=True, slots=True)
class Group:
    id: str
    name: str
    scope: GroupScope
    engagement: str | None = None


@dataclass(frozen=True, slots=True)
class Space:
    """A named part of the deployment's content that roles are given on.

    Deployment data, made by system administrators: no repository says anything about spaces. `name` is
    what a role assignment and a policy name; it is unique in the deployment.
    """

    id: str
    name: str
    description: str = ""


@dataclass(frozen=True, slots=True, order=True)
class SpaceMember:
    """What a space holds: one content group of an engagement, or — `kind` and `group` empty — the whole
    of an engagement.

    `kind` is the kind of artifact the group files: `entity` (whose relations are filed with it),
    `diagram` or `document`. Groups of different kinds may share a name and are different groups.
    """

    engagement: str
    kind: str = ""
    group: str = ""

    @property
    def is_the_whole_engagement(self) -> bool:
        return not self.kind and not self.group


@dataclass(frozen=True, slots=True)
class Membership:
    group_id: str
    principal_id: PrincipalId
    expires_at: int | None = None
    #: Who says the account is in the group: this deployment's administrators, or the identity provider's
    #: groups claim at the account's last login. Only the provider's own are replaced at a login.
    source: MembershipSource = "local"

    def holds_at(self, now: int) -> bool:
        return self.expires_at is None or now < self.expires_at


@dataclass(frozen=True, slots=True)
class RoleAssignment:
    subject_kind: SubjectKind
    subject_id: str
    role: str
    resource: str
    expires_at: int | None = None

    def holds_at(self, now: int) -> bool:
        return self.expires_at is None or now < self.expires_at


@dataclass(frozen=True, slots=True)
class AssignmentChange:
    """One row of the assignment history: a role given or taken, by whom, written with the change."""

    sequence: int
    at: int
    #: The account that made the change, or the name of what did: `system`, `journal-replay`.
    actor: str
    change: Literal["assigned", "removed"]
    assignment: RoleAssignment


@dataclass(frozen=True, slots=True)
class SessionRecord:
    ref: str
    principal_id: PrincipalId
    created_at: int
    last_seen_at: int


@dataclass(frozen=True, slots=True)
class TokenRecord:
    id: str
    principal_id: PrincipalId
    name: str
    scope: TokenScope
    created_at: int
    expires_at: int
    revoked_at: int | None = None
    last_used_at: int | None = None
    last_source: str | None = None

    def usable_at(self, now: int) -> bool:
        return self.revoked_at is None and now < self.expires_at


@dataclass(frozen=True, slots=True)
class TokenSource:
    """One address a token was used from. The first address is expected; a later one is flagged until seen."""

    token_id: str
    source: str
    first_seen_at: int
    flagged: bool


@dataclass(frozen=True, slots=True)
class LoginFailures:
    """Wrong passwords for one account since it last signed in, from every address together."""

    consecutive: int
    last_failure_at: int


@dataclass(frozen=True, slots=True)
class AddressFailures:
    """Wrong passwords for one account from one client address, one after another."""

    address: str
    consecutive: int
    last_failure_at: int


@dataclass(frozen=True, slots=True)
class Notice:
    """Something every system administrator is shown at their next login, such as a local recovery."""

    id: int
    at: int
    kind: str
    detail: str


OAuthGrantKind = Literal["code", "access", "refresh"]


@dataclass(frozen=True, slots=True)
class OAuthGrant:
    """Something the MCP authorization server issued to a client for an account: a code, or a token."""

    kind: OAuthGrantKind
    #: Shared by a refresh token and everything issued from it, so a replayed one ends them all.
    family: str
    client_id: str
    principal_id: PrincipalId
    scopes: tuple[str, ...]
    #: The one MCP address the grant is for (RFC 8707); it is accepted nowhere else.
    resource: str
    expires_at: int
    ended_at: int | None = None
    #: What a code must be redeemed with — the PKCE challenge and the redirect address — and, the code being
    #: the approval's record, the client's name as it was shown and when it was approved.
    detail: Mapping[str, object] = field(default_factory=dict)

    def usable_at(self, now: int) -> bool:
        return self.ended_at is None and now < self.expires_at
