-- Phase 5: versioned evaluation records. Each run is stored. Re-evaluation adds a new version.
CREATE TABLE IF NOT EXISTS evaluations (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    version INTEGER NOT NULL CHECK (version >= 1),
    evaluator_version TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('PASS', 'FAIL', 'INCOMPLETE')),
    critical_failure INTEGER NOT NULL DEFAULT 0 CHECK (critical_failure IN (0, 1)),
    judge_mode TEXT NOT NULL CHECK (judge_mode IN ('live_model', 'offline_fixture', 'unavailable')),
    illustrative_pass_rate REAL,
    created_at TEXT NOT NULL,
    UNIQUE (conversation_id, version)
);

CREATE TABLE IF NOT EXISTS evaluation_metrics (
    evaluation_id TEXT NOT NULL REFERENCES evaluations(id),
    metric_key TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Technical', 'Business')),
    method TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pass', 'fail', 'na', 'unavailable', 'error')),
    score INTEGER CHECK (score IS NULL OR score BETWEEN 1 AND 5),
    reason TEXT NOT NULL,
    evidence_refs TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('none', 'minor', 'major', 'critical')),
    PRIMARY KEY (evaluation_id, metric_key)
);

-- Historical or seeded fixtures carry a visible label so they are never mistaken for live conversations.
ALTER TABLE conversations ADD COLUMN fixture_label TEXT;
