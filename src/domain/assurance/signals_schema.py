"""Security-signals schema: versioned DDL shared by the runtime stores and the
operational upgrade step.

Version 1 is the empty baseline (a fresh store carries no signal tables until a
migration runs). Version 2 creates the signal-snapshot aggregate — the sole signals
model. The list is append-only — never edit a shipped entry; add a new version.

The single exception on record: version 2's table and column names were rewritten
in place (``security_refresh_runs``/``run_id`` → ``security_signal_snapshots``/
``snapshot_id``) rather than added as version 3, because the product is pre-alpha
with no assurance user and no data to preserve. A store stamped version 2 under the
old names is therefore NOT upgradable — it is detected and reported as needing
recreation (see the signals snapshot-schema upgrade step). Do not treat this as a
precedent once any store holds real data.
"""

from __future__ import annotations

# PRAGMAs for a signals-store connection, split by *scope* rather than kept as one
# script — because the two scopes have different failure modes and one of them cannot
# be retried.
#
# `journal_mode` is a property of the **database file**, persists once set, and needs an
# exclusive lock to change. Crucially, **SQLite does not run the busy handler for a
# journal-mode change**: it returns SQLITE_BUSY immediately, however generous the
# connection's timeout. Measured on sqlite 3.45.3 — a second connection asking for WAL
# while a first holds a write transaction fails in 0.000s against a 10s timeout.
#
# Applying both on every open therefore made a concurrent open fail with "database is
# locked" and no way to wait it out, which is a defect in the *open*, not in the caller.
# `apply_signals_pragmas` is the one place that knows this; see its docstring.
#
# Kept separate from the table DDL so opening a store never depends on any particular
# table definition.

#: Durable and file-wide. Set once on the file; every later open finds it already set.
SIGNALS_DURABLE_PRAGMAS_SQL = """
PRAGMA journal_mode = WAL;
"""

#: Per-connection, and free: neither takes a lock, so both are safe on every open even
#: while another connection is mid-write.
SIGNALS_CONNECTION_PRAGMAS_SQL = """
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
"""

_SNAPSHOT_DDL = """
CREATE TABLE IF NOT EXISTS security_signal_snapshots (
    snapshot_id            TEXT PRIMARY KEY,
    anchor_entity_id       TEXT NOT NULL,
    request_id             TEXT NOT NULL,
    request_payload_digest TEXT NOT NULL,
    bom_digest             TEXT NOT NULL DEFAULT '',
    bom_serial             TEXT,
    bom_version            TEXT,
    generator_metadata     TEXT NOT NULL DEFAULT '{}',
    source_metadata        TEXT NOT NULL DEFAULT '{}',
    diagnostics            TEXT NOT NULL DEFAULT '{}',
    status                 TEXT NOT NULL,
    started_at             TEXT NOT NULL,
    completed_at           TEXT,
    activated_at           TEXT,
    superseded_at          TEXT,
    failed_at              TEXT,
    failure_reason         TEXT,
    tlp                    TEXT NOT NULL DEFAULT 'TLP:AMBER',
    UNIQUE (anchor_entity_id, request_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_snapshot_per_anchor
    ON security_signal_snapshots(anchor_entity_id) WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_snapshots_anchor_status
    ON security_signal_snapshots(anchor_entity_id, status);

CREATE TABLE IF NOT EXISTS snapshot_components (
    component_id        TEXT PRIMARY KEY,
    snapshot_id         TEXT NOT NULL,
    source_component_id TEXT NOT NULL DEFAULT '',
    bom_ref             TEXT NOT NULL DEFAULT '',
    purl           TEXT,
    cpe            TEXT,
    name           TEXT NOT NULL,
    version        TEXT,
    component_type TEXT,
    group_name     TEXT,
    directness     TEXT NOT NULL DEFAULT 'unknown',
    tlp            TEXT NOT NULL DEFAULT 'TLP:AMBER',
    FOREIGN KEY (snapshot_id) REFERENCES security_signal_snapshots(snapshot_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_snapshot_components_snapshot ON snapshot_components(snapshot_id);

CREATE UNIQUE INDEX IF NOT EXISTS idx_snapshot_components_source
    ON snapshot_components(snapshot_id, source_component_id);

CREATE TABLE IF NOT EXISTS canonical_vulnerabilities (
    canonical_id TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    merged_into  TEXT
);

CREATE TABLE IF NOT EXISTS vulnerability_aliases (
    alias        TEXT PRIMARY KEY,
    canonical_id TEXT NOT NULL,
    source       TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    FOREIGN KEY (canonical_id) REFERENCES canonical_vulnerabilities(canonical_id)
);

CREATE INDEX IF NOT EXISTS idx_aliases_canonical ON vulnerability_aliases(canonical_id);

CREATE TABLE IF NOT EXISTS snapshot_vulnerability_findings (
    finding_id                 TEXT PRIMARY KEY,
    snapshot_id                TEXT NOT NULL,
    component_id               TEXT NOT NULL,
    canonical_vulnerability_id TEXT NOT NULL,
    severity_band              TEXT,
    cvss_score                 REAL,
    cvss_vector                TEXT,
    severity_source            TEXT,
    applicability              TEXT NOT NULL DEFAULT 'applicable',
    provenance                 TEXT NOT NULL DEFAULT '{}',
    tlp                        TEXT NOT NULL DEFAULT 'TLP:AMBER',
    UNIQUE (snapshot_id, component_id, canonical_vulnerability_id),
    FOREIGN KEY (snapshot_id) REFERENCES security_signal_snapshots(snapshot_id) ON DELETE CASCADE,
    FOREIGN KEY (component_id) REFERENCES snapshot_components(component_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_findings_snapshot ON snapshot_vulnerability_findings(snapshot_id);

CREATE TABLE IF NOT EXISTS vex_assessments (
    assessment_id              TEXT PRIMARY KEY,
    anchor_entity_id           TEXT NOT NULL,
    canonical_component_id     TEXT NOT NULL,
    canonical_vulnerability_id TEXT NOT NULL,
    revision                   INTEGER NOT NULL,
    disposition                TEXT NOT NULL,
    justification              TEXT NOT NULL DEFAULT '',
    author                     TEXT NOT NULL,
    source                     TEXT NOT NULL DEFAULT '',
    created_at                 TEXT NOT NULL,
    tlp                        TEXT NOT NULL DEFAULT 'TLP:AMBER',
    UNIQUE (anchor_entity_id, canonical_component_id, canonical_vulnerability_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_vex_key
    ON vex_assessments(anchor_entity_id, canonical_component_id, canonical_vulnerability_id);
"""

#: Name the VEX column after the vocabulary it holds: the four values are OpenVEX's own
#: ``status`` set, and ``disposition`` matched no standard while colliding with the unrelated
#: disposition an assurance constraint carries.
#:
#: Added as a new version rather than by editing version 2's DDL in place. Editing shipped DDL
#: leaves an existing store stamped current while carrying the old shape, which the migration
#: loop then correctly skips — the failure mode this schema has already suffered once, and the
#: reason ``_signals_migrations`` has to detect and explain it.
_VEX_STATUS_RENAME_DDL = """
ALTER TABLE vex_assessments RENAME COLUMN disposition TO vex_status;
"""

#: Separate the security records by engagement (0.13.0). A snapshot records the engagement it was ingested in;
#: its components and findings are its own and are read through it. A VEX assessment is keyed by its anchor
#: rather than by a snapshot and outlives any one scan, so it records its engagement itself. The canonical
#: vulnerabilities and their aliases are public identifiers and stay shared. Nullable: a record made before
#: this has none until the store's upgrade on open, or a system administrator, gives it one.
_ENGAGEMENT_DDL = """
ALTER TABLE security_signal_snapshots ADD COLUMN engagement TEXT;
ALTER TABLE vex_assessments ADD COLUMN engagement TEXT;
"""

#: One active snapshot per element per engagement, and VEX revisions numbered per engagement (0.13.0). An element an
#: engagement promotes is referenced by others, and each engagement assesses it for itself: an ingest supersedes only
#: its own engagement's active snapshot. The active-snapshot index moves from the anchor to (anchor, engagement); the
#: VEX table is rebuilt to key its revisions by engagement too, which a table constraint cannot be altered to do (no
#: table references it). A store held at most one active snapshot per anchor, so its rows convert as they are.
_PER_ENGAGEMENT_DDL = """
DROP INDEX IF EXISTS idx_one_active_snapshot_per_anchor;
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_snapshot_per_anchor_and_engagement
    ON security_signal_snapshots(anchor_entity_id, COALESCE(engagement, '')) WHERE status = 'active';
CREATE TABLE vex_assessments_by_engagement (
    assessment_id              TEXT PRIMARY KEY,
    anchor_entity_id           TEXT NOT NULL,
    canonical_component_id     TEXT NOT NULL,
    canonical_vulnerability_id TEXT NOT NULL,
    revision                   INTEGER NOT NULL,
    vex_status                 TEXT NOT NULL,
    justification              TEXT NOT NULL DEFAULT '',
    author                     TEXT NOT NULL,
    source                     TEXT NOT NULL DEFAULT '',
    created_at                 TEXT NOT NULL,
    tlp                        TEXT NOT NULL DEFAULT 'TLP:AMBER',
    engagement                 TEXT
);
INSERT INTO vex_assessments_by_engagement (
    assessment_id, anchor_entity_id, canonical_component_id, canonical_vulnerability_id, revision, vex_status,
    justification, author, source, created_at, tlp, engagement
) SELECT
    assessment_id, anchor_entity_id, canonical_component_id, canonical_vulnerability_id, revision, vex_status,
    justification, author, source, created_at, tlp, engagement
FROM vex_assessments;
DROP TABLE vex_assessments;
ALTER TABLE vex_assessments_by_engagement RENAME TO vex_assessments;
CREATE UNIQUE INDEX IF NOT EXISTS idx_vex_revision_per_engagement ON vex_assessments(
    anchor_entity_id, canonical_component_id, canonical_vulnerability_id, COALESCE(engagement, ''), revision
);
CREATE INDEX IF NOT EXISTS idx_vex_key
    ON vex_assessments(anchor_entity_id, canonical_component_id, canonical_vulnerability_id);
"""

#: The identifiers a finding was reported under (0.13.0). The alias table merges every feed's identifiers for one
#: vulnerability across the whole store, so it cannot say which snapshot reported which: a reader of one engagement
#: asking by an identifier only another engagement's scan used would learn that the store had heard of it. A
#: finding records its own, as a JSON list of normalised ids, and a reader is answered from the findings they may
#: read. A finding written before this records none (`[]`) and is read as reporting the whole alias set, as before.
_FINDING_IDENTIFIERS_DDL = """
ALTER TABLE snapshot_vulnerability_findings ADD COLUMN external_ids TEXT NOT NULL DEFAULT '[]';
"""

SIGNALS_MIGRATIONS: list[tuple[int, str]] = [
    (2, _SNAPSHOT_DDL),
    (3, _VEX_STATUS_RENAME_DDL),
    (4, _ENGAGEMENT_DDL),
    (5, _PER_ENGAGEMENT_DDL),
    (6, _FINDING_IDENTIFIERS_DDL),
]

SIGNALS_SCHEMA_VERSION = 6

#: The signals tables whose rows record their engagement, each with the column its id is in; every other signal
#: row is read through one of them.
SIGNALS_ENGAGEMENT_KEYS = (("security_signal_snapshots", "snapshot_id"), ("vex_assessments", "assessment_id"))

#: The version that introduced the signal-snapshot tables. A store stamped at or beyond this must
#: carry them, which is what makes a store stamped here but holding the pre-rename tables
#: detectable. Deliberately its own constant rather than "the current version": tying the check to
#: whichever version happens to be current makes every later migration silently reclassify a
#: pre-rename store as merely outdated, and then try to migrate a schema that has no upgrade path.
SNAPSHOT_TABLES_VERSION = 2


def signals_migration_statements(ddl: str) -> list[str]:
    return [stmt.strip() for stmt in ddl.split(";") if stmt.strip()]
