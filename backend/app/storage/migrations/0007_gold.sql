-- Phase 7: gold dataset. An approved human review becomes an immutable, versioned gold record.

-- 1. Reviews gain an 'approved' status. SQLite cannot change a CHECK constraint in place, so the table is rebuilt.
CREATE TABLE annotations_v7 (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    reviewer_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'submitted', 'approved')),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    submitted_at TEXT,
    approved_at TEXT,
    UNIQUE (conversation_id, reviewer_id)
);

INSERT INTO annotations_v7 (id, conversation_id, reviewer_id, status, revision, payload_json, created_at,
                            updated_at, submitted_at)
SELECT id, conversation_id, reviewer_id, status, revision, payload_json, created_at, updated_at, submitted_at
FROM annotations;

DROP TABLE annotations;

ALTER TABLE annotations_v7 RENAME TO annotations;

-- 2. Gold records. Each approval of a review revision creates one record; a later revision gets a new version.
-- snapshot_json is the full frozen evidence (conversation, trace, states, ground truth, human review, versions).
CREATE TABLE gold_records (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    version INTEGER NOT NULL CHECK (version >= 1),
    annotation_id TEXT NOT NULL REFERENCES annotations(id),
    annotation_revision INTEGER NOT NULL CHECK (annotation_revision >= 1),
    dataset_version TEXT NOT NULL,
    split TEXT NOT NULL CHECK (split IN ('development', 'holdout')),
    scenario_id TEXT NOT NULL,
    scenario_family TEXT NOT NULL,
    human_verdict TEXT NOT NULL CHECK (human_verdict IN ('pass', 'fail')),
    severity TEXT CHECK (severity IS NULL OR severity IN ('minor', 'major', 'critical')),
    source TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    snapshot_hash TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    UNIQUE (conversation_id, version),
    UNIQUE (annotation_id, annotation_revision)
);

CREATE INDEX idx_gold_filters ON gold_records (split, human_verdict, scenario_id);

-- 3. Immutability is enforced by the database, not only by the application.
CREATE TRIGGER gold_records_no_update BEFORE UPDATE ON gold_records
BEGIN
    SELECT RAISE(ABORT, 'gold records are immutable');
END;

CREATE TRIGGER gold_records_no_delete BEFORE DELETE ON gold_records
BEGIN
    SELECT RAISE(ABORT, 'gold records are immutable');
END;
