-- Phase 9: agent-to-agent test runs (Tab 5).
-- requires: foreign_keys_off
-- 1. Rebuild conversations so a run can be labelled as pre-production (environment 'preprod') and seeded
--    dashboard data can be labelled 'seeded_illustrative' later. Every row and column is kept. Child tables refer
--    to conversations by name, so they point at the rebuilt table once it is renamed; the runner checks every
--    foreign key before committing.

CREATE TABLE conversations_v9 (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL REFERENCES snapshots (id) ON DELETE CASCADE,
    customer_id TEXT NOT NULL,
    environment TEXT NOT NULL CHECK (environment IN ('manual_demo', 'preprod', 'simulated_prod')),
    runtime_mode TEXT NOT NULL CHECK (runtime_mode IN ('live_model', 'offline_fixture', 'seeded_illustrative')),
    model_provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'completed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    fixture_label TEXT
);

INSERT INTO conversations_v9 (id, scenario_id, snapshot_id, customer_id, environment, runtime_mode, model_provider,
    model_id, status, created_at, updated_at, fixture_label)
SELECT id, scenario_id, snapshot_id, customer_id, environment, runtime_mode, model_provider,
    model_id, status, created_at, updated_at, fixture_label
FROM conversations;

DROP TABLE conversations;

ALTER TABLE conversations_v9 RENAME TO conversations;

CREATE INDEX idx_conversations_environment ON conversations (environment, created_at);

-- 2. Runs. A batch is one Start click: one or more runs of the same configuration version.

CREATE TABLE test_batches (
    id TEXT PRIMARY KEY,
    config_id TEXT NOT NULL REFERENCES test_agent_configs (id),
    config_version INTEGER NOT NULL,
    run_mode TEXT NOT NULL CHECK (run_mode IN ('live_model', 'offline_fixture')),
    requested_runs INTEGER NOT NULL CHECK (requested_runs BETWEEN 1 AND 5),
    concurrency INTEGER NOT NULL CHECK (concurrency BETWEEN 1 AND 2),
    created_at TEXT NOT NULL
);

CREATE TABLE test_runs (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL REFERENCES test_batches (id),
    position INTEGER NOT NULL,
    config_id TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    scenario_id TEXT NOT NULL,
    run_mode TEXT NOT NULL CHECK (run_mode IN ('live_model', 'offline_fixture')),
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'stopped', 'failed')),
    stop_reason TEXT,
    customer_claim TEXT,
    error_code TEXT,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    exchanges INTEGER NOT NULL DEFAULT 0,
    model_calls INTEGER NOT NULL DEFAULT 0,
    conversation_id TEXT REFERENCES conversations (id),
    evaluation_id TEXT,
    verdict TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    UNIQUE (batch_id, position)
);

CREATE INDEX idx_test_runs_batch ON test_runs (batch_id, position);
CREATE INDEX idx_test_runs_status ON test_runs (status);

-- Everything the live view shows, stored before it is streamed. (run_id, seq) is the stable event ID used for
-- reconnect replay and de-duplication.
CREATE TABLE test_run_events (
    run_id TEXT NOT NULL REFERENCES test_runs (id),
    seq INTEGER NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('run_started', 'stage', 'message', 'tool_started',
        'tool_finished', 'evaluation_started', 'evaluation_finished', 'run_terminal')),
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
);
