"""The identity store's tables.

`accounts` keeps a row for ever: purging removes the name, the e-mail address and the password hash and
leaves the id, so an id is never issued twice and a journal entry naming it still means that account.

`external_identities` links an identity provider's (issuer, subject) to the one local account it logs in
as. The account is the principal; the provider only establishes who is asking.

`oauth_clients` and `oauth_grants` hold what the MCP authorization server issued: registered clients, and
authorization codes, access tokens and refresh tokens as keyed hashes, each with the account, the client,
the scopes and the one resource it is for. A refresh token and everything issued from it share a family.

`role_assignments` and `assignment_history` hold who was given which role on what; the history is written in
the same transaction as the change it records.
"""

from __future__ import annotations

SCHEMA_VERSION = 1

TABLES = """
CREATE TABLE IF NOT EXISTS store_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    login TEXT UNIQUE COLLATE NOCASE,
    display_name TEXT,
    email TEXT,
    password_hash TEXT,
    state TEXT NOT NULL CHECK (state IN ('active', 'disabled', 'purged')),
    created_at INTEGER NOT NULL,
    disabled_at INTEGER,
    expires_at INTEGER
) STRICT;

CREATE TABLE IF NOT EXISTS groups (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    scope TEXT NOT NULL CHECK (scope IN ('deployment', 'engagement')),
    engagement TEXT,
    CHECK ((scope = 'engagement') = (engagement IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX IF NOT EXISTS groups_by_name ON groups (name, IFNULL(engagement, ''));

CREATE TABLE IF NOT EXISTS spaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT ''
) STRICT;

CREATE TABLE IF NOT EXISTS space_members (
    space_id TEXT NOT NULL REFERENCES spaces (id),
    engagement TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '' CHECK (kind IN ('', 'entity', 'diagram', 'document')),
    content_group TEXT NOT NULL DEFAULT '',
    CHECK ((kind = '') = (content_group = '')),
    PRIMARY KEY (space_id, engagement, kind, content_group)
) STRICT;
-- A content group is in one space at most. A whole engagement may be held by a space beside them.
CREATE UNIQUE INDEX IF NOT EXISTS space_members_one_space_per_group
    ON space_members (engagement, kind, content_group) WHERE kind <> '';

CREATE TABLE IF NOT EXISTS memberships (
    group_id TEXT NOT NULL REFERENCES groups (id),
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    expires_at INTEGER,
    source TEXT NOT NULL DEFAULT 'local' CHECK (source IN ('local', 'provider')),
    PRIMARY KEY (group_id, principal_id)
) STRICT;

CREATE TABLE IF NOT EXISTS external_identities (
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    linked_at INTEGER NOT NULL,
    PRIMARY KEY (issuer, subject)
) STRICT;
CREATE INDEX IF NOT EXISTS external_identities_by_principal ON external_identities (principal_id);
CREATE INDEX IF NOT EXISTS memberships_by_principal ON memberships (principal_id);

CREATE TABLE IF NOT EXISTS role_assignments (
    subject_kind TEXT NOT NULL CHECK (subject_kind IN ('account', 'group')),
    subject_id TEXT NOT NULL,
    role TEXT NOT NULL,
    resource TEXT NOT NULL,
    expires_at INTEGER,
    PRIMARY KEY (subject_kind, subject_id, role, resource)
) STRICT;

CREATE TABLE IF NOT EXISTS assignment_history (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    at INTEGER NOT NULL,
    actor TEXT NOT NULL,
    change TEXT NOT NULL CHECK (change IN ('assigned', 'removed')),
    subject_kind TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    role TEXT NOT NULL,
    resource TEXT NOT NULL,
    expires_at INTEGER
) STRICT;

CREATE TABLE IF NOT EXISTS sessions (
    ref TEXT PRIMARY KEY,
    id_hash TEXT NOT NULL UNIQUE,
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    created_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS sessions_by_principal ON sessions (principal_id);

CREATE TABLE IF NOT EXISTS password_links (
    id TEXT PRIMARY KEY,
    secret_hash TEXT NOT NULL UNIQUE,
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    kind TEXT NOT NULL CHECK (kind IN ('invite', 'reset')),
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    created_by TEXT NOT NULL,
    used_at INTEGER
) STRICT;
CREATE INDEX IF NOT EXISTS password_links_by_principal ON password_links (principal_id);

CREATE TABLE IF NOT EXISTS attached_engagements (
    name TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    folder TEXT NOT NULL,
    read_only INTEGER NOT NULL CHECK (read_only IN (0, 1)),
    digest TEXT NOT NULL,
    attached_at INTEGER NOT NULL,
    attached_by TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS address_conflicts (
    principal_id TEXT PRIMARY KEY REFERENCES accounts (id),
    provider_address TEXT NOT NULL,
    since INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS assignment_batches (
    sequence INTEGER PRIMARY KEY,
    batch TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS upgrades_awaiting_merge (
    name TEXT PRIMARY KEY,
    branch TEXT NOT NULL,
    commit_id TEXT NOT NULL,
    since INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS detached_engagements (
    name TEXT PRIMARY KEY,
    detached_at INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS password_link_validity (
    kind TEXT PRIMARY KEY CHECK (kind IN ('invite', 'reset')),
    seconds INTEGER NOT NULL CHECK (seconds > 0),
    changed_at INTEGER NOT NULL,
    changed_by TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS assurance_transport_cap (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    level TEXT NOT NULL,
    changed_at INTEGER NOT NULL,
    changed_by TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS tokens (
    id TEXT PRIMARY KEY,
    secret_hash TEXT NOT NULL UNIQUE,
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    name TEXT NOT NULL,
    scope TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    last_used_at INTEGER,
    last_source TEXT
) STRICT;
CREATE INDEX IF NOT EXISTS tokens_by_principal ON tokens (principal_id);

CREATE TABLE IF NOT EXISTS oauth_clients (
    client_id TEXT PRIMARY KEY,
    document TEXT NOT NULL,
    registered_at INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS oauth_grants (
    secret_hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('code', 'access', 'refresh')),
    family TEXT NOT NULL,
    client_id TEXT NOT NULL,
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    scopes TEXT NOT NULL,
    resource TEXT NOT NULL,
    detail TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    ended_at INTEGER
) STRICT;
CREATE INDEX IF NOT EXISTS oauth_grants_by_family ON oauth_grants (family);
CREATE INDEX IF NOT EXISTS oauth_grants_by_principal ON oauth_grants (principal_id);
CREATE INDEX IF NOT EXISTS oauth_grants_by_client ON oauth_grants (client_id);

CREATE TABLE IF NOT EXISTS token_sources (
    token_id TEXT NOT NULL REFERENCES tokens (id),
    source TEXT NOT NULL,
    first_seen_at INTEGER NOT NULL,
    flagged INTEGER NOT NULL CHECK (flagged IN (0, 1)),
    PRIMARY KEY (token_id, source)
) STRICT;

CREATE TABLE IF NOT EXISTS login_failures (
    principal_id TEXT PRIMARY KEY REFERENCES accounts (id),
    consecutive INTEGER NOT NULL,
    last_failure_at INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS login_failures_by_address (
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    address TEXT NOT NULL,
    consecutive INTEGER NOT NULL,
    last_failure_at INTEGER NOT NULL,
    PRIMARY KEY (principal_id, address)
) STRICT;

CREATE TABLE IF NOT EXISTS reset_requests (
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    at INTEGER NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS reset_requests_by_principal ON reset_requests (principal_id, at);

CREATE TABLE IF NOT EXISTS password_changes_due (
    principal_id TEXT PRIMARY KEY REFERENCES accounts (id),
    since INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at INTEGER NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS notices_seen (
    notice_id INTEGER NOT NULL REFERENCES notices (id),
    principal_id TEXT NOT NULL REFERENCES accounts (id),
    PRIMARY KEY (notice_id, principal_id)
) STRICT;
"""
