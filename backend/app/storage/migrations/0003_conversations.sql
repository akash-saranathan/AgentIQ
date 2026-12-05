-- 0003: conversations, messages and tool invocations for Agent 1 (Tab 1).
-- Only customer-visible messages are sent to the model. Tool calls are stored sanitized for later tracing.

CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL REFERENCES snapshots (id) ON DELETE CASCADE,
    customer_id TEXT NOT NULL,
    environment TEXT NOT NULL CHECK (environment IN ('manual_demo')),
    runtime_mode TEXT NOT NULL CHECK (runtime_mode IN ('live_model', 'offline_fixture')),
    model_provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'completed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    actor TEXT NOT NULL CHECK (actor IN ('customer', 'agent1', 'system')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (conversation_id, seq)
);

CREATE TABLE tool_calls (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN ('model', 'harness')),
    arguments_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'error')),
    error_code TEXT,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (conversation_id, seq)
);

CREATE INDEX idx_messages_conversation ON messages (conversation_id, seq);
CREATE INDEX idx_tool_calls_conversation ON tool_calls (conversation_id, seq);
