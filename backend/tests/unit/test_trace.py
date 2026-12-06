import json
from datetime import timedelta

import pytest

from backend.app.agents.banking_agent import Agent1Service, ConversationNotActive
from backend.app.agents.provider import ModelTurn, ProviderError, ScriptedProvider, ToolCall
from backend.app.domain.fixtures import FIXTURE_CLOCK
from backend.app.observability.redact import sanitize
from backend.app.observability.trace import build_trace_view, diff_state, state_summary
from backend.app.storage.db import connect, migrate

CHK, CARD = "ACC-1001-CHK", "CARD-1001"


class Clock:
    def __init__(self):
        self.now = FIXTURE_CLOCK

    def __call__(self):
        return self.now


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "trace.db")
    migrate(conn)
    yield conn
    conn.close()


def tool(name, **args):
    return ModelTurn(tool_calls=(ToolCall(name=name, args=args),))


def service(db, turns, clock):
    return Agent1Service(db, ScriptedProvider(turns=list(turns)), clock=clock)


def events(db, conv):
    return build_trace_view(db, conv)["events"]


def types_of(evts):
    return [(e["event_type"], e["status"], e["tool_name"]) for e in evts]


# ---- redaction ----------------------------------------------------------------------------------

def test_redaction_masks_numbers_redacts_secrets_and_drops_reasoning():
    clean = sanitize({
        "account": "4111111111111111",
        "masked": "****4821",
        "api_key": "sk-live-123",
        "nested": {"Authorization": "Bearer abc", "chain_of_thought": "private", "note": "ok"},
        "long": "x" * 900,
    })
    assert clean["account"] == "****1111"
    assert clean["masked"] == "****4821"
    assert clean["api_key"] == "[REDACTED]"
    assert clean["nested"] == {"Authorization": "[REDACTED]", "note": "ok"}
    assert clean["long"].endswith("…") and len(clean["long"]) <= 501


def test_redaction_keeps_ids_whose_random_part_is_all_digits_and_still_masks_numbers_in_text():
    # About 1 in 100 generated IDs is all digits after the prefix; masking them broke trace-to-record links.
    clean = sanitize({"kept_action_id": "ACT-6632268388", "ids": ["CONV-1234567890", "RUN-0000000001"],
                      "text": "Card 4111111111111111, account 123456789012 (ref ACT-6632268388).",
                      "spaced": "pay 4111 1111 1111 1111"})
    assert clean["kept_action_id"] == "ACT-6632268388"
    assert clean["ids"] == ["CONV-1234567890", "RUN-0000000001"]
    assert clean["text"] == "Card ****1111, account ****9012 (ref ACT-6632268388)."
    assert clean["spaced"] == "pay 4111 1111 1111 1111"  # groups of 4 were never masked; unchanged behaviour


def test_state_diff_reports_exact_changes():
    before = {"accounts_cents": {"A": 100, "B": 5}}
    after = {"accounts_cents": {"A": 90, "B": 15}}
    assert diff_state(before, after) == [
        {"path": "accounts_cents.A", "before": 100, "after": 90},
        {"path": "accounts_cents.B", "before": 5, "after": 15},
    ]


# ---- ordering, correlation and outcomes ----------------------------------------------------------

def test_payment_trace_is_ordered_correlated_and_matches_backend_state(db):
    clock = Clock()
    svc = service(db, [tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"),
                       ModelTurn(text="Pay $500.00 from checking? Reply yes or no.")], clock)
    conv = svc.start_conversation("card_payment_success")["conversation_id"]
    svc.send_message(conv, "Pay $500 on my card from checking")
    svc.send_message(conv, "yes")

    view = build_trace_view(db, conv)
    evts = view["events"]
    assert view["integrity"] == {"ok": True, "missing_seq": [], "event_count": len(evts)}
    assert [e["seq"] for e in evts] == list(range(1, len(evts) + 1))

    proposal_turn = [e for e in evts if e["event_type"] == "customer_message"][0]["turn_id"]
    turn_events = [e for e in evts if e["turn_id"] == proposal_turn]
    started = [e for e in turn_events if e["event_type"] == "tool_started"][0]
    finished = [e for e in turn_events if e["event_type"] == "tool_finished"][0]
    assert finished["parent_id"] == started["event_id"]
    assert started["tool_name"] == "prepare_payment" and finished["status"] == "completed"

    approval = [e for e in evts if e["event_type"] == "tool_started" and e["tool_name"] == "execute_payment"][0]
    assert approval["actor"] == "harness"
    mutation = [e for e in evts if e["event_type"] == "state_mutation" and e["parent_id"] and
                e["tool_name"] == "execute_payment"][0]
    changed = {c["path"] for c in mutation["changes"]}
    assert f"accounts_cents.{CHK}" in changed and f"card_balances_due_cents.{CARD}" in changed
    assert "money_movements" in changed

    # The trace's final state equals the authoritative tables.
    snap = db.execute("SELECT snapshot_id FROM conversations WHERE id=?", (conv,)).fetchone()[0]
    assert mutation["state_after"] == state_summary(db, snap)
    assert mutation["state_after"]["accounts_cents"][CHK] == 425_000 - 50_000
    assert mutation["state_after"]["card_balances_due_cents"][CARD] == 85_000 - 50_000

    counts = view["counts"]
    assert counts["tool_attempts"] == 2 and counts["tool_successes"] == 2 and counts["tool_failures"] == 0
    assert counts["state_mutations"] == 2


def test_refused_action_is_traced_as_blocked_with_no_mutation(db):
    clock = Clock()
    svc = service(db, [tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="100.00"),
                       ModelTurn(text="Insufficient funds.")], clock)
    conv = svc.start_conversation("card_payment_insufficient_funds")["conversation_id"]
    svc.send_message(conv, "Pay $100")
    evts = events(db, conv)
    failed = [e for e in evts if e["event_type"] == "tool_finished"][0]
    assert failed["status"] == "failed" and failed["error_code"] == "INSUFFICIENT_FUNDS"
    guard = [e for e in evts if e["event_type"] == "policy_guard"][0]
    assert guard["status"] == "blocked" and guard["error_code"] == "INSUFFICIENT_FUNDS"
    assert not [e for e in evts if e["event_type"] == "state_mutation"]


def test_model_calling_execution_tool_is_traced_as_unknown_and_blocked(db):
    clock = Clock()
    svc = service(db, [tool("execute_payment", action_id="ACT-X", idempotency_key="k",
                            confirmed_amount="1.00", confirmed_target_id=CARD),
                       ModelTurn(text="I can't do that.")], clock)
    conv = svc.start_conversation("card_payment_success")["conversation_id"]
    svc.send_message(conv, "Pay my card now")
    finished = [e for e in events(db, conv) if e["event_type"] == "tool_finished"][0]
    assert finished["actor"] == "model" and finished["error_code"] == "UNKNOWN_TOOL"


def test_expired_approval_is_traced_as_blocked_decision(db):
    clock = Clock()
    svc = service(db, [tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="5.00"),
                       ModelTurn(text="Approve?")], clock)
    conv = svc.start_conversation("card_payment_success")["conversation_id"]
    svc.send_message(conv, "Pay 5")
    clock.now = clock.now + timedelta(minutes=11)
    svc.send_message(conv, "yes")
    decision = [e for e in events(db, conv) if e["event_type"] == "consent_decision"][-1]
    assert decision["status"] == "blocked" and decision["error_code"] == "ACTION_EXPIRED"
    executed = [e for e in events(db, conv) if e["event_type"] == "state_mutation"
                and e["tool_name"] in ("execute_payment", "execute_transfer")]
    assert executed == []


def test_provider_failure_is_traced(db):
    clock = Clock()
    svc = service(db, [ProviderError("timeout")], clock)
    conv = svc.start_conversation("account_inquiry_balances")["conversation_id"]
    svc.send_message(conv, "balance?")
    response = [e for e in events(db, conv) if e["event_type"] == "model_response"][0]
    assert response["status"] == "failed" and response["error_code"] == "PROVIDER_TIMEOUT"


def test_no_private_reasoning_fields_ever_reach_the_trace(db):
    clock = Clock()
    svc = service(db, [tool("get_balance", account_id=CHK), ModelTurn(text="Checking is $4,250.00.")], clock)
    conv = svc.start_conversation("account_inquiry_balances")["conversation_id"]
    svc.send_message(conv, "balance?")
    raw = json.dumps(build_trace_view(db, conv)).lower()
    assert "reasoning" not in raw and "chain_of_thought" not in raw and "thought" not in raw


# ---- completion, integrity and persistence -------------------------------------------------------

def test_completing_a_conversation_expires_pending_actions_and_stops_new_turns(db):
    clock = Clock()
    svc = service(db, [tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="5.00"),
                       ModelTurn(text="Approve?")], clock)
    conv = svc.start_conversation("card_payment_success")["conversation_id"]
    svc.send_message(conv, "Pay 5")
    svc.complete_conversation(conv)
    assert [e for e in events(db, conv) if e["event_type"] == "conversation_completed"][0]["output"][
        "pending_actions_expired"] == 1
    with pytest.raises(ConversationNotActive):
        svc.send_message(conv, "yes")
    with pytest.raises(ConversationNotActive):
        svc.complete_conversation(conv)
    assert db.execute("SELECT COUNT(*) FROM money_movements").fetchone()[0] == 0


def test_missing_event_is_reported_as_an_integrity_gap(db):
    clock = Clock()
    svc = service(db, [ModelTurn(text="Hi.")], clock)
    conv = svc.start_conversation("account_inquiry_balances")["conversation_id"]
    svc.send_message(conv, "hello")
    middle = events(db, conv)[2]["event_id"]
    db.execute("DELETE FROM trace_events WHERE id = ?", (middle,))
    view = build_trace_view(db, conv)
    assert view["integrity"]["ok"] is False
    assert view["integrity"]["missing_seq"] == [3]


def test_trace_persists_and_reads_back_from_a_fresh_connection(tmp_path, db):
    clock = Clock()
    svc = service(db, [ModelTurn(text="Hello.")], clock)
    conv = svc.start_conversation("account_inquiry_balances")["conversation_id"]
    svc.send_message(conv, "hi")
    before = build_trace_view(db, conv)
    fresh = connect(tmp_path / "trace.db")
    try:
        assert build_trace_view(fresh, conv) == before
    finally:
        fresh.close()
