-- 0002: deterministic banking environment, consent and money movements.
-- Every business row is scoped by snapshot_id so each conversation gets an isolated copy of state.
-- Money is stored as INTEGER cents only. Debits on transactions are negative cents.

CREATE TABLE snapshots (
    id TEXT PRIMARY KEY,
    fixture_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE customers (
    snapshot_id TEXT NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, id)
);

CREATE TABLE accounts (
    snapshot_id TEXT NOT NULL,
    id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (account_type IN ('checking', 'savings')),
    display_name TEXT NOT NULL,
    masked_number TEXT NOT NULL,
    balance_cents INTEGER NOT NULL CHECK (balance_cents >= 0),
    status TEXT NOT NULL CHECK (status IN ('active', 'frozen')),
    PRIMARY KEY (snapshot_id, id),
    FOREIGN KEY (snapshot_id, customer_id) REFERENCES customers (snapshot_id, id)
);

CREATE TABLE credit_cards (
    snapshot_id TEXT NOT NULL,
    id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    masked_number TEXT NOT NULL,
    balance_due_cents INTEGER NOT NULL CHECK (balance_due_cents >= 0),
    minimum_due_cents INTEGER NOT NULL CHECK (minimum_due_cents >= 0),
    due_date TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, id),
    FOREIGN KEY (snapshot_id, customer_id) REFERENCES customers (snapshot_id, id)
);

CREATE TABLE transactions (
    snapshot_id TEXT NOT NULL,
    id TEXT NOT NULL,
    account_id TEXT,
    card_id TEXT,
    merchant TEXT NOT NULL,
    description TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    posted_on TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('posted', 'pending')),
    PRIMARY KEY (snapshot_id, id),
    -- A transaction belongs to exactly one source: an account or a card.
    CHECK ((account_id IS NULL) <> (card_id IS NULL)),
    FOREIGN KEY (snapshot_id, account_id) REFERENCES accounts (snapshot_id, id),
    FOREIGN KEY (snapshot_id, card_id) REFERENCES credit_cards (snapshot_id, id)
);

CREATE TABLE disputes (
    snapshot_id TEXT NOT NULL,
    id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    transaction_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('submitted', 'pending_hold', 'resolved')),
    created_at TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, id),
    FOREIGN KEY (snapshot_id, transaction_id) REFERENCES transactions (snapshot_id, id)
);

-- Server-side pending money movements that need explicit customer consent (policy P-001).
CREATE TABLE pending_actions (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    action_type TEXT NOT NULL CHECK (action_type IN ('payment', 'transfer')),
    source_account_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    params_hash TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'consumed', 'expired')),
    expires_at TEXT NOT NULL,
    decision_source_message_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE money_movements (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    action_id TEXT NOT NULL UNIQUE REFERENCES pending_actions(id),
    idempotency_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('payment', 'transfer')),
    source_account_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    executed_at TEXT NOT NULL,
    UNIQUE (snapshot_id, idempotency_key)
);

CREATE INDEX idx_transactions_account ON transactions (snapshot_id, account_id);
CREATE INDEX idx_transactions_card ON transactions (snapshot_id, card_id);
CREATE INDEX idx_movements_target ON money_movements (snapshot_id, target_id, amount_cents);
