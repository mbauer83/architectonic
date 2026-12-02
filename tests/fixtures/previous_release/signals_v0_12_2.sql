-- The security-signals schema v0.12.2 wrote (signals schema 3): sqlite_master of a store its
-- migrations created, in creation order. Frozen: a later release must upgrade exactly this.

CREATE TABLE signals_schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE security_signal_snapshots (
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

CREATE UNIQUE INDEX idx_one_active_snapshot_per_anchor
    ON security_signal_snapshots(anchor_entity_id) WHERE status = 'active';

CREATE INDEX idx_snapshots_anchor_status
    ON security_signal_snapshots(anchor_entity_id, status);

CREATE TABLE snapshot_components (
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

CREATE INDEX idx_snapshot_components_snapshot ON snapshot_components(snapshot_id);

CREATE UNIQUE INDEX idx_snapshot_components_source
    ON snapshot_components(snapshot_id, source_component_id);

CREATE TABLE canonical_vulnerabilities (
    canonical_id TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    merged_into  TEXT
);

CREATE TABLE vulnerability_aliases (
    alias        TEXT PRIMARY KEY,
    canonical_id TEXT NOT NULL,
    source       TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    FOREIGN KEY (canonical_id) REFERENCES canonical_vulnerabilities(canonical_id)
);

CREATE INDEX idx_aliases_canonical ON vulnerability_aliases(canonical_id);

CREATE TABLE snapshot_vulnerability_findings (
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

CREATE INDEX idx_findings_snapshot ON snapshot_vulnerability_findings(snapshot_id);

CREATE TABLE vex_assessments (
    assessment_id              TEXT PRIMARY KEY,
    anchor_entity_id           TEXT NOT NULL,
    canonical_component_id     TEXT NOT NULL,
    canonical_vulnerability_id TEXT NOT NULL,
    revision                   INTEGER NOT NULL,
    vex_status                TEXT NOT NULL,
    justification              TEXT NOT NULL DEFAULT '',
    author                     TEXT NOT NULL,
    source                     TEXT NOT NULL DEFAULT '',
    created_at                 TEXT NOT NULL,
    tlp                        TEXT NOT NULL DEFAULT 'TLP:AMBER',
    UNIQUE (anchor_entity_id, canonical_component_id, canonical_vulnerability_id, revision)
);

CREATE INDEX idx_vex_key
    ON vex_assessments(anchor_entity_id, canonical_component_id, canonical_vulnerability_id);

INSERT INTO signals_schema_meta(key, value) VALUES ('schema_version', '3');
