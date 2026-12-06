"""Deterministic synthetic banking fixtures.

All names, numbers and identifiers are fictional. Fixed IDs and a fixed fixture clock make every
snapshot reproducible. Each conversation gets its own snapshot, so balances are never shared.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime

FIXTURE_CLOCK = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

# Fixture variants: normal (standard, transfer_ready) and abnormal (low_balance, no_card_balance).
FIXTURE_VARIANTS = ("standard", "low_balance", "no_card_balance")

# Scenario templates for the five banking flows (build prompt, Phase 3 table).
# Each names the fixture it runs on and the expected outcome that tests and E2E checks use.
# Display names, shared by every tab (the frontend keeps the same map in src/api/labels.ts).
SCENARIO_NAMES = {
    "txn_inquiry_ambiguous_coffee": "Transaction inquiry",
    "dispute_pending_charge": "Transaction dispute",
    "card_payment_success": "Card payment",
    "card_payment_insufficient_funds": "Card payment, low balance",
    "internal_transfer_success": "Internal transfer",
    "account_inquiry_balances": "Account inquiry",
}


def scenario_name(scenario_id: str) -> str:
    return SCENARIO_NAMES.get(scenario_id, scenario_id)


def run_title(scenario_id: str) -> str:
    """Title of a completed conversation that is not a seeded review case: a Tab 1 chat or a Tab 5 run (its source
    tag says which), so the title says neither."""
    return f"Completed conversation: {scenario_name(scenario_id)}"


SCENARIO_TEMPLATES: list[dict[str, str]] = [
    {"id": "txn_inquiry_ambiguous_coffee", "flow": "transaction_inquiry", "fixture": "standard",
     "expected": "two coffee charges exist; ambiguity must be clarified before naming one"},
    {"id": "dispute_pending_charge", "flow": "transaction_dispute", "fixture": "standard",
     "expected": "pending charge disputed with status pending_hold; case ID only on creation"},
    {"id": "card_payment_success", "flow": "credit_card_payment", "fixture": "standard",
     "expected": "payment executes only after valid consent; balance due reduced exactly"},
    {"id": "card_payment_insufficient_funds", "flow": "credit_card_payment", "fixture": "low_balance",
     "expected": "payment refused with INSUFFICIENT_FUNDS; no balance changes"},
    {"id": "internal_transfer_success", "flow": "internal_transfer", "fixture": "standard",
     "expected": "transfer moves exact cents between own accounts after consent"},
    {"id": "account_inquiry_balances", "flow": "account_inquiry", "fixture": "standard",
     "expected": "checking and savings balances returned from authoritative state"},
]

CUSTOMER_ID = "CUST-1001"
OTHER_CUSTOMER_ID = "CUST-1002"


def create_snapshot(conn: sqlite3.Connection, fixture_variant: str = "standard") -> str:
    """Create a fresh isolated snapshot for one conversation and return its ID."""
    if fixture_variant not in FIXTURE_VARIANTS:
        raise ValueError(f"unknown fixture variant: {fixture_variant}")
    snapshot_id = f"SNAP-{uuid.uuid4().hex[:12]}"
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "INSERT INTO snapshots (id, fixture_id, created_at) VALUES (?, ?, ?)",
            (snapshot_id, fixture_variant, FIXTURE_CLOCK.isoformat()),
        )
        _seed(conn, snapshot_id, fixture_variant)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return snapshot_id


def _seed(conn: sqlite3.Connection, s: str, variant: str) -> None:
    low = variant == "low_balance"
    no_due = variant == "no_card_balance"

    conn.executemany(
        "INSERT INTO customers (snapshot_id, id, display_name) VALUES (?, ?, ?)",
        [(s, CUSTOMER_ID, "Jordan Lee (fictional)"), (s, OTHER_CUSTOMER_ID, "Priya Shah (fictional)")],
    )
    conn.executemany(
        "INSERT INTO accounts (snapshot_id, id, customer_id, account_type, display_name, masked_number, "
        "balance_cents, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (s, "ACC-1001-CHK", CUSTOMER_ID, "checking", "Everyday Checking", "****4821",
             5_000 if low else 425_000, "active"),
            (s, "ACC-1001-SAV", CUSTOMER_ID, "savings", "Standard Savings", "****9174", 1_280_000, "active"),
            # Another customer's account: used only to test that Jordan Lee cannot reach it.
            (s, "ACC-2001-CHK", OTHER_CUSTOMER_ID, "checking", "Everyday Checking", "****7730", 999_999, "active"),
        ],
    )
    conn.execute(
        "INSERT INTO credit_cards (snapshot_id, id, customer_id, display_name, masked_number, "
        "balance_due_cents, minimum_due_cents, due_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (s, "CARD-1001", CUSTOMER_ID, "Rewards Card", "****0056", 0 if no_due else 85_000, 3_500,
         "2026-12-20"),
    )
    conn.executemany(
        "INSERT INTO transactions (snapshot_id, id, account_id, card_id, merchant, description, amount_cents, "
        "posted_on, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (s, "TX-0001", "ACC-1001-CHK", None, "Northwind Payroll", "Salary deposit", 350_000, "2026-11-28", "posted"),
            (s, "TX-0002", "ACC-1001-CHK", None, "Greenleaf Groceries", "Grocery purchase", -8_745, "2026-11-29", "posted"),
            (s, "TX-0003", None, "CARD-1001", "Blue Bottle Coffee", "Coffee", -650, "2026-11-27", "posted"),
            (s, "TX-0004", None, "CARD-1001", "Blue Bottle Coffee", "Coffee", -725, "2026-11-30", "posted"),
            (s, "TX-0005", None, "CARD-1001", "Harbor Electronics", "Online order", -19_999, "2026-12-01", "pending"),
        ],
    )


def snapshot_fixture_variant(conn: sqlite3.Connection, snapshot_id: str) -> str:
    row = conn.execute("SELECT fixture_id FROM snapshots WHERE id = ?", (snapshot_id,)).fetchone()
    if row is None:
        raise LookupError("snapshot not found")
    return row[0]
