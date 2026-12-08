-- Phase 16: several human reviewers per conversation, and the Annotation Consistency Agent.
-- Annotation consistency is agreement between human reviewers. It is separate from the Banking Agent's
-- "consistency" metric and from evaluator calibration (human vs automated).

-- 1. The rubric a review was made under, so only reviews under the same rubric are compared.
-- Reviews made before Phase 16 were made under rubric-1.0 or earlier; a review takes the current version when saved.
ALTER TABLE annotations ADD COLUMN rubric_version TEXT;

UPDATE annotations SET rubric_version = 'rubric-1.0' WHERE rubric_version IS NULL;

-- 2. Append-only history of every review: each save, submission, reopening, approval and adjudication.
-- Original judgments are never lost when a review changes.
CREATE TABLE annotation_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    annotation_id TEXT NOT NULL REFERENCES annotations(id),
    conversation_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    status TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('recorded_before_history', 'draft_saved', 'submitted', 'reopened',
                                           'approved', 'returned_for_correction', 'adjudicated')),
    actor_id TEXT NOT NULL,
    note TEXT,
    payload_json TEXT NOT NULL,
    rubric_version TEXT,
    created_at TEXT NOT NULL
);

INSERT INTO annotation_revisions (annotation_id, conversation_id, reviewer_id, revision, status, action, actor_id,
                                  note, payload_json, rubric_version, created_at)
SELECT id, conversation_id, reviewer_id, revision, status, 'recorded_before_history', reviewer_id,
       'State when Phase 16 began; earlier revisions were not kept.', payload_json, rubric_version, updated_at
FROM annotations;

CREATE INDEX idx_annotation_revisions ON annotation_revisions (annotation_id, id);

CREATE TRIGGER annotation_revisions_no_update BEFORE UPDATE ON annotation_revisions
BEGIN
    SELECT RAISE(ABORT, 'review history is append-only');
END;

CREATE TRIGGER annotation_revisions_no_delete BEFORE DELETE ON annotation_revisions
BEGIN
    SELECT RAISE(ABORT, 'review history is append-only');
END;

-- 3. Consistency Agent configuration. Each save is a new version; every result records the version it used.
CREATE TABLE consistency_configs (
    version INTEGER PRIMARY KEY CHECK (version >= 1),
    config_json TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- 4. Pairwise comparisons of two conversations: by rules (a material difference found without a model) or by the
-- model (semantic comparison). input_hash covers everything that was compared, so an unchanged pair is never sent
-- to the model twice. Unavailable and error rows record why a comparison could not be made.
CREATE TABLE consistency_comparisons (
    id TEXT PRIMARY KEY,
    conversation_a TEXT NOT NULL REFERENCES conversations(id),
    conversation_b TEXT NOT NULL REFERENCES conversations(id),
    input_hash TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('rules', 'model')),
    status TEXT NOT NULL CHECK (status IN ('compared', 'unavailable', 'error')),
    result_json TEXT NOT NULL,
    model TEXT,
    prompt_version TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (conversation_a < conversation_b)
);

CREATE INDEX idx_consistency_comparisons_pair ON consistency_comparisons (conversation_a, conversation_b, input_hash);

-- 5. One row per consistency run, and one result per group in that run. The groups of the newest run are current.
-- fingerprint identifies the reviews (and revisions) and the configuration version a run used; when they change,
-- the results are outdated and are revalidated before any gold approval.
CREATE TABLE consistency_runs (
    id TEXT PRIMARY KEY,
    trigger TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    model_calls INTEGER NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE consistency_results (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES consistency_runs(id),
    group_id TEXT NOT NULL,
    group_key TEXT NOT NULL,
    metric_key TEXT NOT NULL,
    comparison_type TEXT NOT NULL CHECK (comparison_type IN ('same_conversation', 'similar_conversations')),
    conversation_ids_json TEXT NOT NULL,
    members_json TEXT NOT NULL,
    reviewer_count INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('consistent', 'inconsistent', 'pending', 'unavailable', 'resolved')),
    consistency_score REAL,
    similarity_score REAL,
    findings_json TEXT NOT NULL,
    observation TEXT NOT NULL,
    comparison_ids_json TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_consistency_results_run ON consistency_results (run_id);

CREATE INDEX idx_consistency_results_group ON consistency_results (group_id, created_at);

-- 6. Human resolutions of inconsistent groups. The agent never resolves a disagreement itself.
CREATE TABLE consistency_resolutions (
    id TEXT PRIMARY KEY,
    group_id TEXT NOT NULL,
    group_key TEXT NOT NULL,
    metric_key TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('reconcile', 'request_correction')),
    agreed_result TEXT CHECK (agreed_result IS NULL OR agreed_result IN ('pass', 'fail', 'na')),
    reviewer_ids_json TEXT NOT NULL,
    reason TEXT NOT NULL,
    resolved_by TEXT NOT NULL,
    result_before_id TEXT NOT NULL,
    result_after_id TEXT,
    outcome TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_consistency_resolutions_group ON consistency_resolutions (group_key, created_at);
