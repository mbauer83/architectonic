"""The identity store: one SQLite file, one connection, one writer at a time.

A write is one `BEGIN IMMEDIATE` transaction, so a rule checked inside it (the last system administrator) is checked
against the state the change is made to. A change to who may do what raises the generation in the same
transaction; bookkeeping (a session seen, a token used, a failed login) does not.

The file holds password hashes and personal data and is created readable by its owner only.
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from src.application.identity.records import (
    Account,
    AssuranceTransportCapStated,
    AttachedEngagement,
    Group,
    LinkKind,
    LinkValidityChanged,
    Membership,
    OAuthGrant,
    PasswordLink,
    RoleAssignment,
    SessionRecord,
    Space,
    SpaceMember,
    StoreMeta,
    TokenRecord,
)
from src.domain.identity.principal import PrincipalId
from src.infrastructure.identity._schema import SCHEMA_VERSION, TABLES
from src.infrastructure.identity._sqlite_view import SqliteIdentityView


class IdentityStoreUnusable(RuntimeError):
    """The file is not an identity store this version can open."""


def new_epoch() -> str:
    return secrets.token_hex(16)


class _SqliteIdentityChange(SqliteIdentityView):
    """One transaction's writes. `_moved` records whether any of them changed who may do what."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        super().__init__(connection)
        self._moved = False
        self._generation_floor = 0

    def _run(self, sql: str, *parameters: object) -> int:
        return self._db.execute(sql, parameters).rowcount

    def _authority(self, sql: str, *parameters: object) -> int:
        changed = self._run(sql, *parameters)
        self._moved = self._moved or changed > 0
        return changed

    def insert_account(self, account: Account) -> None:
        self._authority(
            "INSERT INTO accounts (id, login, display_name, email, password_hash, state, created_at, disabled_at, "
            "expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            account.id, account.login, account.display_name, account.email, account.password_hash, account.state,
            account.created_at, account.disabled_at, account.expires_at,
        )

    def replace_account(self, account: Account) -> None:
        self._authority(
            "UPDATE accounts SET login = ?, display_name = ?, email = ?, password_hash = ?, state = ?, "
            "disabled_at = ?, expires_at = ? WHERE id = ?",
            account.login, account.display_name, account.email, account.password_hash, account.state,
            account.disabled_at, account.expires_at, account.id,
        )

    def insert_group(self, group: Group) -> None:
        self._authority(
            "INSERT INTO groups (id, name, scope, engagement) VALUES (?, ?, ?, ?)",
            group.id, group.name, group.scope, group.engagement,
        )

    def rename_group(self, group_id: str, name: str) -> None:
        self._authority("UPDATE groups SET name = ? WHERE id = ?", name, group_id)

    def delete_group(self, group_id: str) -> None:
        self._authority("DELETE FROM memberships WHERE group_id = ?", group_id)
        self._authority("DELETE FROM groups WHERE id = ?", group_id)

    def insert_space(self, space: Space) -> None:
        self._authority(
            "INSERT INTO spaces (id, name, description) VALUES (?, ?, ?)", space.id, space.name, space.description,
        )

    def replace_space(self, space: Space) -> None:
        self._authority(
            "UPDATE spaces SET name = ?, description = ? WHERE id = ?", space.name, space.description, space.id,
        )

    def delete_space(self, space_id: str) -> None:
        self._authority("DELETE FROM space_members WHERE space_id = ?", space_id)
        self._authority("DELETE FROM spaces WHERE id = ?", space_id)

    def replace_space_members(self, space_id: str, members: tuple[SpaceMember, ...]) -> None:
        self._authority("DELETE FROM space_members WHERE space_id = ?", space_id)
        for member in members:
            self._authority(
                "INSERT INTO space_members (space_id, engagement, kind, content_group) VALUES (?, ?, ?, ?)",
                space_id, member.engagement, member.kind, member.group,
            )

    def put_membership(self, membership: Membership) -> None:
        self._authority(
            "INSERT INTO memberships (group_id, principal_id, expires_at, source) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (group_id, principal_id) DO UPDATE SET expires_at = excluded.expires_at, "
            "source = excluded.source",
            membership.group_id, membership.principal_id, membership.expires_at, membership.source,
        )

    def put_oauth_client(self, client_id: str, document: str, at: int) -> None:
        self._run(
            "INSERT INTO oauth_clients (client_id, document, registered_at) VALUES (?, ?, ?) "
            "ON CONFLICT (client_id) DO UPDATE SET document = excluded.document",
            client_id, document, at,
        )

    def insert_oauth_grant(self, grant: OAuthGrant, secret_hash: str) -> None:
        self._run(
            "INSERT INTO oauth_grants (secret_hash, kind, family, client_id, principal_id, scopes, resource, detail, "
            "expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            secret_hash, grant.kind, grant.family, grant.client_id, grant.principal_id,
            json.dumps(list(grant.scopes)), grant.resource, json.dumps(dict(grant.detail)), grant.expires_at,
        )

    def end_oauth_grant(self, secret_hash: str, at: int) -> bool:
        return self._run(
            "UPDATE oauth_grants SET ended_at = ? WHERE secret_hash = ? AND ended_at IS NULL", at, secret_hash,
        ) > 0

    def end_oauth_family(self, family: str, at: int) -> int:
        return self._run("UPDATE oauth_grants SET ended_at = ? WHERE family = ? AND ended_at IS NULL", at, family)

    def end_oauth_grants_of(self, principal_id: PrincipalId, at: int) -> int:
        return self._run(
            "UPDATE oauth_grants SET ended_at = ? WHERE principal_id = ? AND ended_at IS NULL", at, principal_id,
        )

    def link_external(self, issuer: str, subject: str, principal_id: PrincipalId, at: int) -> None:
        self._run(
            "INSERT INTO external_identities (issuer, subject, principal_id, linked_at) VALUES (?, ?, ?, ?)",
            issuer, subject, principal_id, at,
        )

    def unlink_externals_of(self, principal_id: PrincipalId) -> None:
        self._run("DELETE FROM external_identities WHERE principal_id = ?", principal_id)

    def remove_membership(self, group_id: str, principal_id: PrincipalId) -> bool:
        return self._authority(
            "DELETE FROM memberships WHERE group_id = ? AND principal_id = ?", group_id, principal_id
        ) > 0

    def _history(self, change: str, assignment: RoleAssignment, actor: str, at: int) -> None:
        self._run(
            "INSERT INTO assignment_history (at, actor, change, subject_kind, subject_id, role, resource, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            at, actor, change, assignment.subject_kind, assignment.subject_id, assignment.role, assignment.resource,
            assignment.expires_at,
        )

    def put_assignment(self, assignment: RoleAssignment, *, actor: str, at: int) -> None:
        self._authority(
            "INSERT INTO role_assignments (subject_kind, subject_id, role, resource, expires_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (subject_kind, subject_id, role, resource) "
            "DO UPDATE SET expires_at = excluded.expires_at",
            assignment.subject_kind, assignment.subject_id, assignment.role, assignment.resource,
            assignment.expires_at,
        )
        self._history("assigned", assignment, actor, at)

    def remove_assignment(self, assignment: RoleAssignment, *, actor: str, at: int) -> bool:
        removed = self._authority(
            "DELETE FROM role_assignments WHERE subject_kind = ? AND subject_id = ? AND role = ? AND resource = ?",
            assignment.subject_kind, assignment.subject_id, assignment.role, assignment.resource,
        ) > 0
        if removed:
            self._history("removed", assignment, actor, at)
        return removed

    def insert_session(self, session: SessionRecord, id_hash: str) -> None:
        self._run(
            "INSERT INTO sessions (ref, id_hash, principal_id, created_at, last_seen_at) VALUES (?, ?, ?, ?, ?)",
            session.ref, id_hash, session.principal_id, session.created_at, session.last_seen_at,
        )

    def touch_session(self, ref: str, at: int) -> None:
        self._run("UPDATE sessions SET last_seen_at = ? WHERE ref = ?", at, ref)

    def delete_session(self, ref: str) -> None:
        self._run("DELETE FROM sessions WHERE ref = ?", ref)

    def mark_password_change_due(self, principal_id: PrincipalId, at: int) -> None:
        self._run("INSERT OR REPLACE INTO password_changes_due (principal_id, since) VALUES (?, ?)", principal_id, at)

    def clear_password_change_due(self, principal_id: PrincipalId) -> None:
        self._run("DELETE FROM password_changes_due WHERE principal_id = ?", principal_id)

    def put_attached_engagement(self, engagement: AttachedEngagement) -> None:
        self._run(
            "INSERT INTO attached_engagements (name, source, folder, read_only, digest, attached_at, attached_by)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            engagement.name, engagement.source, engagement.folder, int(engagement.read_only), engagement.digest,
            engagement.attached_at, engagement.attached_by,
        )

    def drop_attached_engagement(self, name: str) -> bool:
        return self._run("DELETE FROM attached_engagements WHERE name = ?", name) > 0

    def open_address_conflict(self, principal_id: PrincipalId, provider_address: str, since: int) -> None:
        self._run(
            "INSERT INTO address_conflicts (principal_id, provider_address, since) VALUES (?, ?, ?) "
            "ON CONFLICT (principal_id) DO UPDATE SET provider_address = excluded.provider_address",
            principal_id, provider_address, since,
        )

    def close_address_conflict(self, principal_id: PrincipalId) -> bool:
        return self._run("DELETE FROM address_conflicts WHERE principal_id = ?", principal_id) > 0

    def await_merge(self, name: str, branch: str, commit: str, since: int) -> None:
        self._run(
            "INSERT OR REPLACE INTO upgrades_awaiting_merge (name, branch, commit_id, since) VALUES (?, ?, ?, ?)",
            name, branch, commit, since,
        )

    def end_awaited_merge(self, name: str) -> None:
        self._run("DELETE FROM upgrades_awaiting_merge WHERE name = ?", name)

    def mark_batch(self, batch: str, sequences: tuple[int, ...]) -> None:
        for sequence in sequences:
            self._run("INSERT INTO assignment_batches (sequence, batch) VALUES (?, ?)", sequence, batch)

    def mark_detached(self, name: str, at: int) -> None:
        self._authority("INSERT OR REPLACE INTO detached_engagements (name, detached_at) VALUES (?, ?)", name, at)

    def unmark_detached(self, name: str) -> None:
        self._authority("DELETE FROM detached_engagements WHERE name = ?", name)

    def state_password_link_validity(self, validity: LinkValidityChanged) -> None:
        self._run(
            "INSERT OR REPLACE INTO password_link_validity (kind, seconds, changed_at, changed_by) VALUES (?, ?, ?, ?)",
            validity.kind, validity.seconds, validity.changed_at, validity.changed_by,
        )

    def drop_password_link_validity(self, kind: LinkKind) -> None:
        self._run("DELETE FROM password_link_validity WHERE kind = ?", kind)

    def state_assurance_transport_cap(self, cap: AssuranceTransportCapStated) -> None:
        # Who may see how much: it moves the generation, as a grant does.
        self._authority(
            "INSERT OR REPLACE INTO assurance_transport_cap (id, level, changed_at, changed_by) VALUES (1, ?, ?, ?)",
            cap.level, cap.changed_at, cap.changed_by,
        )

    def drop_assurance_transport_cap(self) -> None:
        self._authority("DELETE FROM assurance_transport_cap WHERE id = 1")

    def insert_password_link(self, link: PasswordLink, secret_hash: str) -> None:
        self._run(
            "INSERT INTO password_links (id, secret_hash, principal_id, kind, created_at, expires_at, created_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            link.id, secret_hash, link.principal_id, link.kind, link.created_at, link.expires_at, link.created_by,
        )

    def use_password_link(self, link_id: str, at: int) -> None:
        self._run("UPDATE password_links SET used_at = ? WHERE id = ? AND used_at IS NULL", at, link_id)

    def drop_unused_password_links_of(self, principal_id: PrincipalId) -> int:
        return self._run("DELETE FROM password_links WHERE principal_id = ? AND used_at IS NULL", principal_id)

    def delete_sessions_of(self, principal_id: PrincipalId) -> int:
        return self._authority("DELETE FROM sessions WHERE principal_id = ?", principal_id)

    def insert_token(self, token: TokenRecord, secret_hash: str) -> None:
        self._authority(
            "INSERT INTO tokens (id, secret_hash, principal_id, name, scope, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            token.id, secret_hash, token.principal_id, token.name, json.dumps(token.scope.to_record()),
            token.created_at, token.expires_at,
        )

    def revoke_token(self, token_id: str, at: int) -> bool:
        return self._authority(
            "UPDATE tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", at, token_id
        ) > 0

    def record_token_use(self, token_id: str, source: str | None, at: int) -> None:
        self._run("UPDATE tokens SET last_used_at = ?, last_source = ? WHERE id = ?", at, source, token_id)
        if source is None:
            return
        first = self._one("SELECT 1 FROM token_sources WHERE token_id = ? LIMIT 1", token_id) is None
        self._run(
            "INSERT OR IGNORE INTO token_sources (token_id, source, first_seen_at, flagged) VALUES (?, ?, ?, ?)",
            token_id, source, at, 0 if first else 1,
        )

    def acknowledge_token_sources(self, token_id: str) -> None:
        self._run("UPDATE token_sources SET flagged = 0 WHERE token_id = ?", token_id)

    def record_login_failure(self, principal_id: PrincipalId, address: str, at: int, *, lapsing_after: int) -> None:
        self._run(
            "INSERT INTO login_failures (principal_id, consecutive, last_failure_at) VALUES (?, 1, ?) "
            "ON CONFLICT (principal_id) DO UPDATE SET consecutive = consecutive + 1, "
            "last_failure_at = excluded.last_failure_at",
            principal_id, at,
        )
        lapsed = at - lapsing_after
        self._run(
            "DELETE FROM login_failures_by_address WHERE principal_id = ? AND last_failure_at <= ?",
            principal_id, lapsed,
        )
        self._run(
            "INSERT INTO login_failures_by_address (principal_id, address, consecutive, last_failure_at) "
            "VALUES (?, ?, 1, ?) ON CONFLICT (principal_id, address) DO UPDATE SET "
            "consecutive = consecutive + 1, last_failure_at = excluded.last_failure_at",
            principal_id, address, at,
        )

    def clear_login_failures(self, principal_id: PrincipalId) -> None:
        self._run("DELETE FROM login_failures WHERE principal_id = ?", principal_id)
        self._run("DELETE FROM login_failures_by_address WHERE principal_id = ?", principal_id)

    def add_notice(self, *, at: int, kind: str, detail: str, seen_by: PrincipalId | None = None) -> None:
        notice = self._db.execute("INSERT INTO notices (at, kind, detail) VALUES (?, ?, ?)", (at, kind, detail))
        if seen_by is not None:
            self._run(
                "INSERT INTO notices_seen (notice_id, principal_id) VALUES (?, ?)", notice.lastrowid, seen_by,
            )

    def mark_notices_seen(self, principal_id: PrincipalId) -> None:
        self._run(
            "INSERT OR IGNORE INTO notices_seen (notice_id, principal_id) SELECT id, ? FROM notices", principal_id
        )

    def start_new_epoch(self, *, generation_floor: int) -> StoreMeta:
        """Make this a new store instance whose generations continue above `generation_floor`.

        Every session is removed with the old epoch: their hashes were keyed under it.
        """
        self._run("UPDATE store_meta SET value = ? WHERE key = 'epoch'", new_epoch())
        self._run("DELETE FROM sessions")
        self._generation_floor = generation_floor
        self._moved = True
        return StoreMeta(self.meta().epoch, self.generation_after_commit())

    def generation_after_commit(self) -> int:
        current = max(self.meta().generation, self._generation_floor)
        return current + 1 if self._moved else current

    def _seal(self) -> None:
        if self._moved:
            self._run("UPDATE store_meta SET value = ? WHERE key = 'generation'", str(self.generation_after_commit()))
            self._moved = False


class SqliteIdentityStore:
    """Opens, and on first use creates, the store at `path`."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        created = not path.exists()
        if created:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        # One connection shared under the lock; `isolation_level=None` leaves transactions to this class.
        # The busy timeout is for the other process that may hold the file: the `arch-identity` command.
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = FULL")
        self._prepare(created)

    def _prepare(self, created: bool) -> None:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for statement in filter(None, (part.strip() for part in TABLES.split(";"))):
                    self._db.execute(statement)
                initial = {"schema_version": str(SCHEMA_VERSION), "epoch": new_epoch(), "generation": "0"}
                for key, value in initial.items():
                    self._db.execute("INSERT OR IGNORE INTO store_meta (key, value) VALUES (?, ?)", (key, value))
                version = self._db.execute("SELECT value FROM store_meta WHERE key = 'schema_version'").fetchone()
                if int(version["value"]) != SCHEMA_VERSION:
                    raise IdentityStoreUnusable(
                        f"{self.path} is an identity store of schema {version['value']}; this version reads "
                        f"schema {SCHEMA_VERSION}."
                    )
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    @contextmanager
    def reading(self) -> Iterator[SqliteIdentityView]:
        with self._lock:
            self._db.execute("BEGIN")
            try:
                yield SqliteIdentityView(self._db)
            finally:
                self._db.execute("COMMIT")

    @contextmanager
    def writing(self) -> Iterator[_SqliteIdentityChange]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            change = _SqliteIdentityChange(self._db)
            try:
                yield change
                change._seal()
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._db.close()
