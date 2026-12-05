-- Phase 6: human review. Human ratings live apart from automated evaluations and never change the transcript or trace.
CREATE TABLE IF NOT EXISTS annotation_cases (
    case_key TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL UNIQUE REFERENCES conversations(id),
    title TEXT NOT NULL,
    ground_truth_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- One review per conversation and reviewer. revision increases on every save, which guards against lost updates.
CREATE TABLE IF NOT EXISTS annotations (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    reviewer_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'submitted')),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    submitted_at TEXT,
    UNIQUE (conversation_id, reviewer_id)
);
