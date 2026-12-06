-- Phase 13: every customer message and every conversation view looks up the conversation's pending approval.
-- Without an index that read scanned the whole table (227 rows on the test database, growing with every payment).
CREATE INDEX IF NOT EXISTS idx_pending_actions_conversation ON pending_actions (conversation_id, status);
