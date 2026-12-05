-- 0004: ordered trace of observable execution (Tab 2). Only sanitized data is stored.
-- seq is unique per conversation and gap-checked when read. parent_id links a tool_finished to its tool_started.

CREATE TABLE trace_events (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    turn_id TEXT,
    parent_id TEXT REFERENCES trace_events (id),
    event_type TEXT NOT NULL CHECK (event_type IN (
        'conversation_started', 'customer_message', 'agent_message', 'model_request', 'model_response',
        'tool_started', 'tool_finished', 'policy_guard', 'consent_decision', 'state_mutation',
        'conversation_completed')),
    actor TEXT NOT NULL CHECK (actor IN ('customer', 'agent1', 'model', 'harness', 'system')),
    status TEXT NOT NULL CHECK (status IN ('info', 'started', 'completed', 'failed', 'passed', 'blocked')),
    tool_name TEXT,
    input_json TEXT,
    output_json TEXT,
    state_before_json TEXT,
    state_after_json TEXT,
    duration_ms INTEGER,
    error_code TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (conversation_id, seq)
);

CREATE INDEX idx_trace_conversation ON trace_events (conversation_id, seq);
