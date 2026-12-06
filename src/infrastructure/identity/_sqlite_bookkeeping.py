"""The identity store's bookkeeping writes: a session seen, a token used, a wrong password, a notice, a reset
somebody asked for, a client registered with the authorization server.

None of them changes who may do what, so none raises the store's generation; the change class adds the writes
that do.
"""

from __future__ import annotations

from src.domain.identity.principal import PrincipalId
from src.infrastructure.identity._sqlite_view import SqliteIdentityView


class SqliteIdentityBookkeeping(SqliteIdentityView):
    """Writes of one transaction that leave the generation where it is."""

    def _run(self, sql: str, *parameters: object) -> int:
        return self._db.execute(sql, parameters).rowcount

    def touch_session(self, ref: str, at: int) -> None:
        self._run("UPDATE sessions SET last_seen_at = ? WHERE ref = ?", at, ref)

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

    def record_reset_request(self, principal_id: PrincipalId, at: int, *, forgetting_before: int) -> None:
        self._run("DELETE FROM reset_requests WHERE at <= ?", forgetting_before)
        self._run("INSERT INTO reset_requests (principal_id, at) VALUES (?, ?)", principal_id, at)

    def put_oauth_client(self, client_id: str, document: str, at: int) -> None:
        self._run(
            "INSERT INTO oauth_clients (client_id, document, registered_at) VALUES (?, ?, ?) "
            "ON CONFLICT (client_id) DO UPDATE SET document = excluded.document",
            client_id, document, at,
        )

    def drop_ungranted_oauth_clients(self, registered_before: int) -> int:
        return self._run(
            "DELETE FROM oauth_clients WHERE registered_at < ? AND NOT EXISTS "
            "(SELECT 1 FROM oauth_grants WHERE oauth_grants.client_id = oauth_clients.client_id)",
            registered_before,
        )
