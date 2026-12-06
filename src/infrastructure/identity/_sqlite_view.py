"""Reading the identity store: every query one consistent view answers."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping

from src.application.identity.records import (
    Account,
    AddressFailures,
    AssignmentChange,
    AssuranceTransportCapStated,
    AttachedEngagement,
    Group,
    LinkKind,
    LinkValidityChanged,
    LoginFailures,
    Membership,
    Notice,
    OAuthGrant,
    PasswordLink,
    RoleAssignment,
    SessionRecord,
    Space,
    SpaceMember,
    StoreMeta,
    TokenRecord,
    TokenSource,
)
from src.domain.identity.principal import PrincipalId
from src.domain.identity.token_scope import TokenScope

_ACCOUNT = "id, login, display_name, email, password_hash, state, created_at, disabled_at, expires_at"
_TOKEN = "id, principal_id, name, scope, created_at, expires_at, revoked_at, last_used_at, last_source"
_SESSION = "ref, principal_id, created_at, last_seen_at"
_OAUTH_GRANT = "kind, family, client_id, principal_id, scopes, resource, detail, expires_at, ended_at"


def _account(row: sqlite3.Row) -> Account:
    return Account(
        id=PrincipalId(row["id"]), login=row["login"], display_name=row["display_name"], email=row["email"],
        password_hash=row["password_hash"], state=row["state"], created_at=row["created_at"],
        disabled_at=row["disabled_at"], expires_at=row["expires_at"],
    )


def _token(row: sqlite3.Row) -> TokenRecord:
    return TokenRecord(
        id=row["id"], principal_id=PrincipalId(row["principal_id"]), name=row["name"],
        scope=TokenScope.from_record(json.loads(row["scope"])), created_at=row["created_at"],
        expires_at=row["expires_at"], revoked_at=row["revoked_at"], last_used_at=row["last_used_at"],
        last_source=row["last_source"],
    )


def _session(row: sqlite3.Row) -> SessionRecord:
    return SessionRecord(
        ref=row["ref"], principal_id=PrincipalId(row["principal_id"]),
        created_at=row["created_at"], last_seen_at=row["last_seen_at"],
    )


def _assignment(row: sqlite3.Row) -> RoleAssignment:
    return RoleAssignment(row["subject_kind"], row["subject_id"], row["role"], row["resource"], row["expires_at"])


def _oauth_grant(row: sqlite3.Row) -> OAuthGrant:
    return OAuthGrant(
        kind=row["kind"], family=row["family"], client_id=row["client_id"],
        principal_id=PrincipalId(row["principal_id"]), scopes=tuple(json.loads(row["scopes"])),
        resource=row["resource"], expires_at=row["expires_at"], ended_at=row["ended_at"],
        detail=json.loads(row["detail"]),
    )


_MEMBERSHIP = "group_id, principal_id, expires_at, source"


def _membership(row: sqlite3.Row) -> Membership:
    return Membership(row["group_id"], PrincipalId(row["principal_id"]), row["expires_at"], row["source"])


def _group(row: sqlite3.Row) -> Group:
    return Group(row["id"], row["name"], row["scope"], row["engagement"])


_LINK = "id, principal_id, kind, created_at, expires_at, created_by, used_at"


def _link(row: sqlite3.Row) -> PasswordLink:
    return PasswordLink(
        row["id"], PrincipalId(row["principal_id"]), row["kind"], row["created_at"], row["expires_at"],
        row["created_by"], row["used_at"],
    )


class SqliteIdentityView:
    """The queries, over a connection whose transaction the store opened."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def _one(self, sql: str, *parameters: object) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self._db.execute(sql, parameters).fetchone()
        return row

    def _all(self, sql: str, *parameters: object) -> list[sqlite3.Row]:
        return self._db.execute(sql, parameters).fetchall()

    def _meta_value(self, key: str) -> str:
        row = self._one("SELECT value FROM store_meta WHERE key = ?", key)
        if row is None:
            raise LookupError(f"The identity store states no {key}.")
        return str(row["value"])

    def meta(self) -> StoreMeta:
        return StoreMeta(epoch=self._meta_value("epoch"), generation=int(self._meta_value("generation")))

    def account(self, principal_id: PrincipalId) -> Account | None:
        row = self._one(f"SELECT {_ACCOUNT} FROM accounts WHERE id = ?", principal_id)
        return _account(row) if row else None

    def account_by_login(self, login: str) -> Account | None:
        row = self._one(f"SELECT {_ACCOUNT} FROM accounts WHERE login = ?", login)
        return _account(row) if row else None

    def accounts(self) -> tuple[Account, ...]:
        return tuple(_account(row) for row in self._all(f"SELECT {_ACCOUNT} FROM accounts ORDER BY created_at, id"))

    def group(self, group_id: str) -> Group | None:
        row = self._one("SELECT id, name, scope, engagement FROM groups WHERE id = ?", group_id)
        return _group(row) if row else None

    def groups(self) -> tuple[Group, ...]:
        return tuple(_group(row) for row in self._all("SELECT id, name, scope, engagement FROM groups ORDER BY name"))

    def space(self, space_id: str) -> Space | None:
        row = self._one("SELECT id, name, description FROM spaces WHERE id = ?", space_id)
        return Space(row["id"], row["name"], row["description"]) if row else None

    def space_by_name(self, name: str) -> Space | None:
        row = self._one("SELECT id, name, description FROM spaces WHERE name = ?", name)
        return Space(row["id"], row["name"], row["description"]) if row else None

    def spaces(self) -> tuple[Space, ...]:
        rows = self._all("SELECT id, name, description FROM spaces ORDER BY name")
        return tuple(Space(row["id"], row["name"], row["description"]) for row in rows)

    def space_members(self, space_id: str) -> tuple[SpaceMember, ...]:
        rows = self._all(
            "SELECT engagement, kind, content_group FROM space_members WHERE space_id = ? "
            "ORDER BY engagement, kind, content_group", space_id,
        )
        return tuple(SpaceMember(row["engagement"], row["kind"], row["content_group"]) for row in rows)

    def space_content(self) -> tuple[tuple[str, SpaceMember], ...]:
        """Every space by name with each thing it holds; a space that holds nothing is not in it."""
        rows = self._all(
            "SELECT spaces.name AS name, engagement, kind, content_group FROM space_members "
            "JOIN spaces ON spaces.id = space_members.space_id ORDER BY name, engagement, kind, content_group",
        )
        return tuple(
            (row["name"], SpaceMember(row["engagement"], row["kind"], row["content_group"])) for row in rows
        )

    def password_change_due(self, principal_id: PrincipalId) -> bool:
        return self._one("SELECT 1 FROM password_changes_due WHERE principal_id = ?", principal_id) is not None

    def password_link_by_hash(self, secret_hash: str) -> PasswordLink | None:
        row = self._one(f"SELECT {_LINK} FROM password_links WHERE secret_hash = ?", secret_hash)
        return _link(row) if row else None

    def password_links_of(self, principal_id: PrincipalId) -> tuple[PasswordLink, ...]:
        rows = self._all(
            f"SELECT {_LINK} FROM password_links WHERE principal_id = ? ORDER BY created_at, id", principal_id,
        )
        return tuple(_link(row) for row in rows)

    def reset_requests_since(self, principal_id: PrincipalId, since: int) -> int:
        row = self._one(
            "SELECT COUNT(*) AS sent FROM reset_requests WHERE principal_id = ? AND at > ?", principal_id, since,
        )
        return int(row["sent"]) if row else 0

    def address_conflicts(self) -> Mapping[PrincipalId, tuple[str, int]]:
        rows = self._all("SELECT principal_id, provider_address, since FROM address_conflicts")
        return {PrincipalId(row["principal_id"]): (row["provider_address"], row["since"]) for row in rows}

    def assignment_batches(self) -> Mapping[int, str]:
        return {row["sequence"]: row["batch"] for row in self._all("SELECT sequence, batch FROM assignment_batches")}

    def upgrades_awaiting_merge(self) -> Mapping[str, tuple[str, str, int]]:
        rows = self._all("SELECT name, branch, commit_id, since FROM upgrades_awaiting_merge")
        return {row["name"]: (row["branch"], row["commit_id"], row["since"]) for row in rows}

    def engagements_detached_since(self) -> Mapping[str, int]:
        rows = self._all("SELECT name, detached_at FROM detached_engagements")
        return {row["name"]: row["detached_at"] for row in rows}

    def detached_engagements(self) -> frozenset[str]:
        return frozenset(row["name"] for row in self._all("SELECT name FROM detached_engagements"))

    def attached_engagements(self) -> tuple[AttachedEngagement, ...]:
        rows = self._all(
            "SELECT name, source, folder, read_only, digest, attached_at, attached_by FROM attached_engagements"
            " ORDER BY name",
        )
        return tuple(
            AttachedEngagement(
                row["name"], row["source"], row["folder"], bool(row["read_only"]), row["digest"],
                row["attached_at"], PrincipalId(row["attached_by"]),
            )
            for row in rows
        )

    def password_link_validity(self, kind: LinkKind) -> LinkValidityChanged | None:
        row = self._one(
            "SELECT kind, seconds, changed_at, changed_by FROM password_link_validity WHERE kind = ?", kind,
        )
        return LinkValidityChanged(
            row["kind"], row["seconds"], row["changed_at"], PrincipalId(row["changed_by"]),
        ) if row else None

    def assurance_transport_cap(self) -> AssuranceTransportCapStated | None:
        row = self._one("SELECT level, changed_at, changed_by FROM assurance_transport_cap WHERE id = 1")
        return AssuranceTransportCapStated(
            row["level"], row["changed_at"], PrincipalId(row["changed_by"]),
        ) if row else None

    def account_of_external(self, issuer: str, subject: str) -> PrincipalId | None:
        row = self._one(
            "SELECT principal_id FROM external_identities WHERE issuer = ? AND subject = ?", issuer, subject,
        )
        return PrincipalId(row["principal_id"]) if row else None

    def provider_of(self, principal_id: PrincipalId) -> str | None:
        row = self._one(
            "SELECT issuer FROM external_identities WHERE principal_id = ? ORDER BY linked_at LIMIT 1", principal_id,
        )
        return row["issuer"] if row else None

    def providers(self) -> Mapping[PrincipalId, str]:
        rows = self._all("SELECT principal_id, issuer FROM external_identities ORDER BY linked_at DESC")
        return {PrincipalId(row["principal_id"]): row["issuer"] for row in rows}

    def accounts_by_email(self, email: str) -> tuple[Account, ...]:
        rows = self._all(f"SELECT {_ACCOUNT} FROM accounts WHERE email = ? COLLATE NOCASE ORDER BY id", email)
        return tuple(_account(row) for row in rows)

    def oauth_client(self, client_id: str) -> str | None:
        row = self._one("SELECT document FROM oauth_clients WHERE client_id = ?", client_id)
        return str(row["document"]) if row else None

    def oauth_client_count(self) -> int:
        row = self._one("SELECT COUNT(*) AS clients FROM oauth_clients")
        return int(row["clients"]) if row else 0

    def oauth_grant(self, secret_hash: str) -> OAuthGrant | None:
        row = self._one(f"SELECT {_OAUTH_GRANT} FROM oauth_grants WHERE secret_hash = ?", secret_hash)
        return _oauth_grant(row) if row else None

    def oauth_family(self, family: str) -> tuple[OAuthGrant, ...]:
        rows = self._all(f"SELECT {_OAUTH_GRANT} FROM oauth_grants WHERE family = ? ORDER BY rowid", family)
        return tuple(_oauth_grant(row) for row in rows)

    def oauth_grants_of(self, principal_id: PrincipalId) -> tuple[OAuthGrant, ...]:
        rows = self._all(
            f"SELECT {_OAUTH_GRANT} FROM oauth_grants WHERE principal_id = ? ORDER BY family, rowid", principal_id,
        )
        return tuple(_oauth_grant(row) for row in rows)

    def oauth_grants(self) -> tuple[OAuthGrant, ...]:
        rows = self._all(f"SELECT {_OAUTH_GRANT} FROM oauth_grants ORDER BY family, rowid")
        return tuple(_oauth_grant(row) for row in rows)

    def memberships_of(self, principal_id: PrincipalId) -> tuple[Membership, ...]:
        rows = self._all(
            f"SELECT {_MEMBERSHIP} FROM memberships WHERE principal_id = ? ORDER BY group_id",
            principal_id,
        )
        return tuple(_membership(row) for row in rows)

    def members_of(self, group_id: str) -> tuple[Membership, ...]:
        rows = self._all(
            f"SELECT {_MEMBERSHIP} FROM memberships WHERE group_id = ? ORDER BY principal_id",
            group_id,
        )
        return tuple(_membership(row) for row in rows)

    def assignments(self) -> tuple[RoleAssignment, ...]:
        rows = self._all(
            "SELECT subject_kind, subject_id, role, resource, expires_at FROM role_assignments "
            "ORDER BY subject_kind, subject_id, role, resource"
        )
        return tuple(_assignment(row) for row in rows)

    def assignment_history(self) -> tuple[AssignmentChange, ...]:
        rows = self._all(
            "SELECT sequence, at, actor, change, subject_kind, subject_id, role, resource, expires_at "
            "FROM assignment_history ORDER BY sequence"
        )
        return tuple(
            AssignmentChange(row["sequence"], row["at"], row["actor"], row["change"], _assignment(row)) for row in rows
        )

    def session_by_hash(self, id_hash: str) -> SessionRecord | None:
        row = self._one(f"SELECT {_SESSION} FROM sessions WHERE id_hash = ?", id_hash)
        return _session(row) if row else None

    def session(self, ref: str) -> SessionRecord | None:
        row = self._one(f"SELECT {_SESSION} FROM sessions WHERE ref = ?", ref)
        return _session(row) if row else None

    def sessions_of(self, principal_id: PrincipalId) -> tuple[SessionRecord, ...]:
        rows = self._all(f"SELECT {_SESSION} FROM sessions WHERE principal_id = ? ORDER BY ref", principal_id)
        return tuple(_session(row) for row in rows)

    def token_by_hash(self, secret_hash: str) -> TokenRecord | None:
        row = self._one(f"SELECT {_TOKEN} FROM tokens WHERE secret_hash = ?", secret_hash)
        return _token(row) if row else None

    def token(self, token_id: str) -> TokenRecord | None:
        row = self._one(f"SELECT {_TOKEN} FROM tokens WHERE id = ?", token_id)
        return _token(row) if row else None

    def tokens_of(self, principal_id: PrincipalId) -> tuple[TokenRecord, ...]:
        rows = self._all(f"SELECT {_TOKEN} FROM tokens WHERE principal_id = ? ORDER BY created_at, id", principal_id)
        return tuple(_token(row) for row in rows)

    def tokens(self) -> tuple[TokenRecord, ...]:
        return tuple(_token(row) for row in self._all(f"SELECT {_TOKEN} FROM tokens ORDER BY created_at, id"))

    def token_sources(self, token_id: str) -> tuple[TokenSource, ...]:
        rows = self._all(
            "SELECT token_id, source, first_seen_at, flagged FROM token_sources WHERE token_id = ? "
            "ORDER BY first_seen_at, source",
            token_id,
        )
        return tuple(
            TokenSource(row["token_id"], row["source"], row["first_seen_at"], bool(row["flagged"])) for row in rows
        )

    def login_failures(self, principal_id: PrincipalId) -> LoginFailures | None:
        row = self._one(
            "SELECT consecutive, last_failure_at FROM login_failures WHERE principal_id = ?", principal_id
        )
        return LoginFailures(row["consecutive"], row["last_failure_at"]) if row else None

    def login_failures_by_address(self, principal_id: PrincipalId) -> tuple[AddressFailures, ...]:
        rows = self._all(
            "SELECT address, consecutive, last_failure_at FROM login_failures_by_address WHERE principal_id = ? "
            "ORDER BY last_failure_at, address", principal_id,
        )
        return tuple(AddressFailures(row["address"], row["consecutive"], row["last_failure_at"]) for row in rows)

    def notices_unseen_by(self, principal_id: PrincipalId) -> tuple[Notice, ...]:
        rows = self._all(
            "SELECT id, at, kind, detail FROM notices WHERE id NOT IN "
            "(SELECT notice_id FROM notices_seen WHERE principal_id = ?) ORDER BY id",
            principal_id,
        )
        return tuple(Notice(row["id"], row["at"], row["kind"], row["detail"]) for row in rows)
