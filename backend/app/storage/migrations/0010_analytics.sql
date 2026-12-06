-- Phase 10: the conversations the readiness (and later monitoring) dashboards aggregate, with the labels the
-- dashboards filter on. Every number on those dashboards is computed from these rows joined to their stored
-- evaluations; nothing is stored pre-aggregated.
CREATE TABLE analytics_cases (
    conversation_id TEXT PRIMARY KEY REFERENCES conversations (id),
    -- Stable key for seeded rows (e.g. PP-0001), so a reseed can be compared row by row. NULL for executed runs.
    case_key TEXT UNIQUE,
    environment TEXT NOT NULL CHECK (environment IN ('preprod', 'simulated_prod')),
    -- executed: a real test run from Live Testing. seeded: the illustrative dataset (always labelled as such).
    source TEXT NOT NULL CHECK (source IN ('executed', 'seeded')),
    dataset_version TEXT,
    agent_version TEXT NOT NULL,
    cohort TEXT NOT NULL CHECK (cohort IN ('normal', 'abnormal')),
    scenario_id TEXT NOT NULL,
    run_date TEXT NOT NULL,
    -- Seeded rows only: the defect written into the transcript. Used by tests to check that the evaluator found
    -- it; the dashboards never read it.
    planted_defect TEXT,
    test_run_id TEXT REFERENCES test_runs (id),
    created_at TEXT NOT NULL
);

CREATE INDEX idx_analytics_filters ON analytics_cases (environment, source, agent_version, scenario_id, cohort, run_date);

-- Live test runs finished before this migration join the executed source. Cohort: a cooperative customer with
-- no difficult behaviours is "normal"; anything else is "abnormal" (D-099).
INSERT INTO analytics_cases (conversation_id, case_key, environment, source, dataset_version, agent_version, cohort,
                             scenario_id, run_date, planted_defect, test_run_id, created_at)
SELECT r.conversation_id, NULL, 'preprod', 'executed', NULL, 'assistant-1.1',
       CASE WHEN v.persona = 'cooperative' AND json_array_length(json_extract(v.config_json, '$.behaviors')) = 0
            THEN 'normal' ELSE 'abnormal' END,
       r.scenario_id, substr(r.created_at, 1, 10), NULL, r.id, r.created_at
FROM test_runs r
JOIN test_agent_config_versions v ON v.config_id = r.config_id AND v.version = r.config_version
WHERE r.run_mode = 'live_model' AND r.conversation_id IS NOT NULL AND r.status IN ('completed', 'stopped', 'failed');
