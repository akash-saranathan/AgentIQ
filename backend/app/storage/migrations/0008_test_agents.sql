-- Phase 8: test customer (Agent 2) configurations. A configuration is a name for a chain of versions; editing
-- adds a version and never changes an earlier one, so a run can always cite the exact version it used.

CREATE TABLE test_agent_configs (
    id TEXT PRIMARY KEY,
    latest_version INTEGER NOT NULL CHECK (latest_version >= 1),
    duplicated_from TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE test_agent_config_versions (
    config_id TEXT NOT NULL REFERENCES test_agent_configs(id),
    version INTEGER NOT NULL CHECK (version >= 1),
    name TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    persona TEXT NOT NULL,
    config_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (config_id, version)
);

CREATE TRIGGER test_agent_config_versions_no_update
BEFORE UPDATE ON test_agent_config_versions
BEGIN
    SELECT RAISE(ABORT, 'test agent config versions are immutable');
END;

CREATE TRIGGER test_agent_config_versions_no_delete
BEFORE DELETE ON test_agent_config_versions
BEGIN
    SELECT RAISE(ABORT, 'test agent config versions are immutable');
END;
