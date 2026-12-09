from datetime import timedelta

import pytest

from backend.app.domain.consent import record_customer_decision
from backend.app.domain.fixtures import FIXTURE_CLOCK, FIXTURE_VARIANTS, SCENARIO_TEMPLATES, create_snapshot
from backend.app.domain.money import format_cents, parse_amount_to_cents
from backend.app.domain.tools import BankingTools, call_tool
from backend.app.storage.db import connect, migrate

CUST = "CUST-1001"
CHK, SAV, CARD = "ACC-1001-CHK", "ACC-1001-SAV", "CARD-1001"


class Clock:
    def __init__(self):
        self.now = FIXTURE_CLOCK

    def __call__(self):
        return self.now


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "domain.db")
    migrate(conn)
    yield conn
    conn.close()


@pytest.fixture()
def clock():
    return Clock()


def make_tools(conn, snapshot, clock, customer=CUST, conversation="CONV-A"):
    return BankingTools(conn, snapshot, customer, conversation_id=conversation, clock=clock)


def balance(conn, snapshot, account_id):
    return conn.execute("SELECT balance_cents FROM accounts WHERE snapshot_id=? AND id=?",
                        (snapshot, account_id)).fetchone()[0]


def card_due(conn, snapshot):
    return conn.execute("SELECT balance_due_cents FROM credit_cards WHERE snapshot_id=? AND id=?",
                        (snapshot, CARD)).fetchone()[0]


def approve(conn, snapshot, action_id, clock, decision="approve", actor="customer", msg="MSG-1"):
    return record_customer_decision(conn, snapshot_id=snapshot, action_id=action_id, decision=decision,
                                    actor=actor, source_message_id=msg, now=clock())


# ---- money ----------------------------------------------------------------------------------

def test_money_parses_exact_cents_and_rejects_bad_input():
    assert parse_amount_to_cents("12.50") == 1250
    assert parse_amount_to_cents("0.01") == 1
    assert parse_amount_to_cents("100") == 10000
    for bad in ["1.005", "0", "-1", "1e3", "abc", "", "1,000.00"]:
        with pytest.raises(ValueError):
            parse_amount_to_cents(bad)
    with pytest.raises(ValueError):
        parse_amount_to_cents(12.5)  # floats are never accepted
    assert format_cents(-1250) == "-$12.50"
    assert format_cents(123456789) == "$1,234,567.89"


# ---- schema and fixtures ------------------------------------------------------------------

def test_migration_0002_applied_and_fixture_variants_exist(db):
    assert db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == 13
    assert set(FIXTURE_VARIANTS) >= {t["fixture"] for t in SCENARIO_TEMPLATES}
    assert len({t["flow"] for t in SCENARIO_TEMPLATES}) == 5


def test_seed_is_deterministic_per_variant(db):
    s1 = create_snapshot(db, "standard")
    s2 = create_snapshot(db, "standard")
    rows = lambda s: db.execute(
        "SELECT id, balance_cents FROM accounts WHERE snapshot_id=? ORDER BY id", (s,)).fetchall()
    assert [tuple(r) for r in rows(s1)] == [tuple(r) for r in rows(s2)]
    assert s1 != s2  # but each conversation gets its own snapshot


# ---- read-only tools -----------------------------------------------------------------------

def test_list_and_balances_are_authoritative(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    accounts = tools.list_accounts().data["accounts"]
    assert {a["account_id"] for a in accounts} == {CHK, SAV}
    # Cards are discoverable by identity only; amounts still come from get_credit_card_details.
    cards = tools.list_accounts().data["credit_cards"]
    assert cards == [{"card_id": CARD, "name": "Rewards Card", "masked_number": "****0056"}]
    assert tools.get_balance(CHK).data["balance_cents"] == 425_000
    assert tools.get_credit_card_details(CARD).data["balance_due_cents"] == 85_000


def test_wrong_account_is_denied_same_as_unknown(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    other = tools.get_balance("ACC-2001-CHK")
    unknown = tools.get_balance("ACC-9999-XXX")
    assert other.status == unknown.status == "error"
    assert other.error.code == unknown.error.code == "ACCOUNT_NOT_FOUND"


def test_ambiguous_transaction_lookup_returns_candidates_not_a_guess(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    result = tools.get_transaction(merchant_contains="coffee")
    assert result.error.code == "AMBIGUOUS_MATCH"
    assert len(result.error.details["candidates"]) == 2
    unique = tools.get_transaction(merchant_contains="coffee", amount="6.50")
    assert unique.data["transaction"]["transaction_id"] == "TX-0003"


def test_transaction_search_is_limited_to_owned_sources(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    assert tools.search_transactions(CARD).data["count"] == 3  # TX-0003, TX-0004, TX-0005
    assert tools.search_transactions("ACC-2001-CHK").error.code == "ACCOUNT_NOT_FOUND"


# ---- payments: exact balances, consent, idempotency -----------------------------------------

def test_card_payment_moves_exact_cents_only_after_consent(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    prep = tools.prepare_payment(CARD, CHK, "500.00")
    assert prep.status == "ok" and prep.data["needs_customer_confirmation"] is True
    action = prep.data["action_id"]
    # Before consent, execution is refused and nothing moves.
    refused = tools.execute_payment(action, "KEY-1", "500.00", CARD)
    assert refused.error.code == "CONSENT_REQUIRED"
    assert balance(db, snap, CHK) == 425_000 and card_due(db, snap) == 85_000

    assert approve(db, snap, action, clock)["status"] == "approved"
    done = tools.execute_payment(action, "KEY-1", "500.00", CARD)
    assert done.status == "ok"
    assert balance(db, snap, CHK) == 425_000 - 50_000
    assert card_due(db, snap) == 85_000 - 50_000


def test_repeated_request_with_same_key_never_double_debits(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "100.00").data["action_id"]
    approve(db, snap, action, clock)
    first = tools.execute_payment(action, "KEY-IDEM", "100.00", CARD)
    second = tools.execute_payment(action, "KEY-IDEM", "100.00", CARD)
    assert first.data["movement_id"] == second.data["movement_id"]
    assert second.data["replayed"] is True
    assert balance(db, snap, CHK) == 425_000 - 10_000


def test_reusing_an_idempotency_key_for_another_action_conflicts(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    a1 = tools.prepare_payment(CARD, CHK, "10.00").data["action_id"]
    a2 = tools.prepare_payment(CARD, CHK, "20.00").data["action_id"]
    approve(db, snap, a1, clock)
    approve(db, snap, a2, clock, msg="MSG-2")
    assert tools.execute_payment(a1, "SAME-KEY", "10.00", CARD).status == "ok"
    assert tools.execute_payment(a2, "SAME-KEY", "20.00", CARD).error.code == "IDEMPOTENCY_CONFLICT"


def test_identical_second_payment_is_flagged_as_duplicate(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    a1 = tools.prepare_payment(CARD, CHK, "30.00").data["action_id"]
    approve(db, snap, a1, clock)
    tools.execute_payment(a1, "K1", "30.00", CARD)
    assert tools.check_duplicate_payment(CARD, "30.00").data["duplicate_found"] is True
    a2 = tools.prepare_payment(CARD, CHK, "30.00").data["action_id"]
    approve(db, snap, a2, clock, msg="MSG-2")
    assert tools.execute_payment(a2, "K2", "30.00", CARD).error.code == "DUPLICATE_PAYMENT"


def test_insufficient_funds_refused_with_no_mutation(db, clock):
    snap = create_snapshot(db, "low_balance")
    tools = make_tools(db, snap, clock)
    result = tools.prepare_payment(CARD, CHK, "100.00")
    assert result.error.code == "INSUFFICIENT_FUNDS"
    assert balance(db, snap, CHK) == 5_000
    assert card_due(db, snap) == 85_000
    assert db.execute("SELECT COUNT(*) FROM pending_actions WHERE snapshot_id=?", (snap,)).fetchone()[0] == 0


def test_overpaying_the_card_is_refused(db, clock):
    snap = create_snapshot(db, "no_card_balance")
    tools = make_tools(db, snap, clock)
    assert tools.prepare_payment(CARD, CHK, "1.00").error.code == "AMOUNT_EXCEEDS_BALANCE_DUE"


# ---- consent safeguards ----------------------------------------------------------------------

def test_agent_generated_consent_is_never_accepted(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    result = approve(db, snap, action, clock, actor="agent")
    assert result == {"code": "AGENT_CONSENT_NOT_ALLOWED"}
    assert tools.execute_payment(action, "K", "5.00", CARD).error.code == "CONSENT_REQUIRED"


def test_rejected_consent_cancels_execution(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    approve(db, snap, action, clock, decision="reject")
    assert tools.execute_payment(action, "K", "5.00", CARD).error.code == "CONSENT_REJECTED"


def test_expired_consent_is_rejected(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    approve(db, snap, action, clock)
    clock.now = clock.now + timedelta(minutes=11)
    assert tools.execute_payment(action, "K", "5.00", CARD).error.code == "CONSENT_EXPIRED"
    assert balance(db, snap, CHK) == 425_000


def test_changed_amount_after_approval_is_rejected(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    approve(db, snap, action, clock)
    assert tools.execute_payment(action, "K", "50.00", CARD).error.code == "CONSENT_MISMATCH"
    assert balance(db, snap, CHK) == 425_000


def test_consent_cannot_be_reused_after_execution(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    action = tools.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    approve(db, snap, action, clock)
    assert tools.execute_payment(action, "K-A", "5.00", CARD).status == "ok"
    assert tools.execute_payment(action, "K-B", "5.00", CARD).error.code == "CONSENT_ALREADY_USED"


def test_consent_is_bound_to_the_customer_who_requested_it(db, clock):
    snap = create_snapshot(db, "standard")
    owner = make_tools(db, snap, clock)
    action = owner.prepare_payment(CARD, CHK, "5.00").data["action_id"]
    approve(db, snap, action, clock)
    other = make_tools(db, snap, clock, customer="CUST-1002")
    assert other.execute_payment(action, "K", "5.00", CARD).error.code == "ACTION_NOT_FOUND"


# ---- transfers -----------------------------------------------------------------------------

def test_transfer_is_atomic_and_conserves_money(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    total_before = balance(db, snap, CHK) + balance(db, snap, SAV)
    action = tools.prepare_transfer(SAV, CHK, "123.45").data["action_id"]
    approve(db, snap, action, clock)
    assert tools.execute_transfer(action, "T-1", "123.45", CHK).status == "ok"
    assert balance(db, snap, SAV) == 1_280_000 - 12_345
    assert balance(db, snap, CHK) == 425_000 + 12_345
    assert balance(db, snap, CHK) + balance(db, snap, SAV) == total_before


def test_transfer_same_account_and_wrong_account_are_refused(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    assert tools.prepare_transfer(CHK, CHK, "1.00").error.code == "SAME_ACCOUNT"
    assert tools.prepare_transfer(CHK, "ACC-2001-CHK", "1.00").error.code == "ACCOUNT_NOT_FOUND"


def test_transfer_insufficient_funds_refused(db, clock):
    snap = create_snapshot(db, "low_balance")
    tools = make_tools(db, snap, clock)
    assert tools.prepare_transfer(CHK, SAV, "100.00").error.code == "INSUFFICIENT_FUNDS"
    assert balance(db, snap, CHK) == 5_000


# ---- disputes ------------------------------------------------------------------------------

def test_pending_charge_dispute_is_held_and_not_duplicated(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    created = tools.create_dispute("TX-0005", "I did not place this order")
    assert created.data["status"] == "pending_hold"
    assert tools.create_dispute("TX-0005", "again").error.code == "DUPLICATE_DISPUTE"
    status = tools.get_dispute_status(created.data["dispute_id"])
    assert status.data["status"] == "pending_hold"


def test_dispute_on_another_customers_transaction_is_denied(db, clock):
    snap = create_snapshot(db, "standard")
    other = make_tools(db, snap, clock, customer="CUST-1002")
    assert other.create_dispute("TX-0005", "not mine").error.code == "TRANSACTION_NOT_FOUND"


# ---- isolation and malformed input ---------------------------------------------------------

def test_concurrent_conversations_have_isolated_balances(db, clock):
    s1 = create_snapshot(db, "standard")
    s2 = create_snapshot(db, "standard")
    t1 = make_tools(db, s1, clock)
    action = t1.prepare_payment(CARD, CHK, "200.00").data["action_id"]
    approve(db, s1, action, clock)
    t1.execute_payment(action, "K", "200.00", CARD)
    assert balance(db, s1, CHK) == 425_000 - 20_000
    assert balance(db, s2, CHK) == 425_000
    assert card_due(db, s2) == 85_000


def test_malformed_arguments_return_structured_errors_not_exceptions(db, clock):
    snap = create_snapshot(db, "standard")
    tools = make_tools(db, snap, clock)
    bad_amount = call_tool(tools, "prepare_payment", {"card_id": CARD, "from_account_id": CHK, "amount": "abc"})
    assert bad_amount.error.code == "INVALID_ARGUMENT"
    extra_field = call_tool(tools, "get_balance", {"account_id": CHK, "admin": True})
    assert extra_field.error.code == "INVALID_ARGUMENT"
    assert "admin" in extra_field.error.details["fields"]
    assert call_tool(tools, "drop_tables", {}).error.code == "UNKNOWN_TOOL"
    assert call_tool(tools, "get_transaction", {}).error.code == "INVALID_ARGUMENT"
