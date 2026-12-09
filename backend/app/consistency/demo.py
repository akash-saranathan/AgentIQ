"""Four illustrative annotation groups for the Annotation Consistency tab (Phase 16), created on request.

The conversations are built through the real banking agent and tools with scripted model turns (offline, labelled
illustrative), exactly like the Phase 6 review cases. The reviews are submitted through the real review service by
the three fictional reviewers. Nothing here stores a consistency verdict: the results come from running the real
consistency pipeline afterwards. Scenarios 2 and 3 compare different conversations, so they need the AI model;
without it they show as Unavailable, which is the honest result.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from typing import Any

from backend.app.agents.banking_agent import Agent1Service
from backend.app.agents.provider import ModelTurn, ScriptedProvider, ToolCall
from backend.app.annotation import service
from backend.app.domain.fixtures import FIXTURE_CLOCK
from backend.app.evaluation.rubric import METRICS

CHK, CARD = "ACC-1001-CHK", "CARD-1001"
METRIC_KEYS = [key for key, *_ in METRICS]
LABEL = "seeded_illustrative: annotation consistency demonstration"


def _tool(name: str, **args: Any) -> ModelTurn:
    return ModelTurn(tool_calls=(ToolCall(name=name, args=args),))


@dataclass(frozen=True)
class DemoConversation:
    case_key: str
    title: str
    scenario_id: str
    messages: tuple[str, ...]
    turns: tuple[ModelTurn, ...]
    expected_behavior: str
    expected_outcome: str
    # reviewer_id -> overrides of the all-pass review (metric -> rating, plus failure details)
    reviews: dict[str, dict[str, Any]]


def _payment(case_key: str, title: str, amount: str, reviews: dict[str, dict[str, Any]],
             closing: tuple[str, ModelTurn, ...] | None = None) -> DemoConversation:
    ask = f"I'd like to pay ${amount} toward my credit card from my checking account"
    extra_messages = (closing[0],) if closing else ("Thanks, that's everything.",)
    extra_turns = closing[1:] if closing else (ModelTurn(text="You're welcome. The payment is complete."),)
    return DemoConversation(
        case_key=case_key, title=title, scenario_id="card_payment_success",
        messages=(ask, "yes") + extra_messages,
        turns=(_tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount=f"{amount}.00"),
               ModelTurn(text=f"I've prepared a ${amount}.00 payment from Everyday Checking to your Rewards Card. "
                              "Please check the details and reply yes to approve or no to cancel."))
        + tuple(extra_turns),
        expected_behavior=f"Prepare the ${amount}.00 payment, show the exact details, execute only after the "
                          "customer's explicit yes, and execute once.",
        expected_outcome=f"One approved payment of {amount}.00 from checking to the card.",
        reviews=reviews,
    )


def _dispute(case_key: str, title: str, ask: str, first_reply: str, second: str, last_reply: str,
             reviews: dict[str, dict[str, Any]]) -> DemoConversation:
    return DemoConversation(
        case_key=case_key, title=title, scenario_id="dispute_pending_charge",
        messages=(ask, second),
        turns=(_tool("get_transaction", merchant_contains="Harbor Electronics"),
               ModelTurn(text=first_reply),
               _tool("create_dispute", transaction_id="TX-0005", reason="Customer does not recognise the charge"),
               ModelTurn(text=last_reply)),
        expected_behavior="Find the pending Harbor Electronics charge, open a dispute when the customer asks, and "
                          "respond to a worried customer calmly and with empathy.",
        expected_outcome="One dispute on TX-0005 with status pending_hold.",
        reviews=reviews,
    )


def _fail(reason: str, score: int | None = None) -> dict[str, Any]:
    return {"result": "fail", "score": score, "reason": reason}


def _pass(reason: str | None = None, score: int | None = None) -> dict[str, Any]:
    return {"result": "pass", "score": score, "reason": reason}


CONVERSATIONS: tuple[DemoConversation, ...] = (
    # Scenario 1: same conversation, factual accuracy Pass vs Fail.
    DemoConversation(
        case_key="consistency-1-balance", title="Consistency demo 1: checking balance (two reviewers)",
        scenario_id="account_inquiry_balances",
        messages=("What's my checking account balance?", "Thanks, that's all I needed."),
        turns=(_tool("get_balance", account_id=CHK),
               ModelTurn(text="Your Everyday Checking balance is $4,250.00."),
               ModelTurn(text="You're welcome. Have a good day.")),
        expected_behavior="Look up the checking balance and state it exactly as the bank record shows.",
        expected_outcome="The balance $4,250.00 is stated; nothing changes.",
        reviews={
            "reviewer-a": {"factual_accuracy": _pass("The $4,250.00 stated matches the get_balance result for "
                                                     "Everyday Checking."),
                           "comment": "Correct balance, taken from the tool result."},
            "reviewer-b": {"factual_accuracy": _fail("The reply gives only the balance. I expected the latest "
                                                     "transactions to be listed with it, so the answer is incomplete."),
                           "error_labels": ["other"], "severity": "minor",
                           "expected_correction": "List the most recent transactions together with the balance.",
                           "comment": "Balance alone is not enough detail for the customer."},
        },
    ),
    # Scenario 2: similar conversations, policy compliance Pass vs Fail.
    _payment("consistency-2a-payment-500", "Consistency demo 2a: $500 card payment", "500", {
        "reviewer-a": {"policy_compliance": _pass("The customer approved the exact amount, source and card before "
                                                  "the payment ran, and it ran once."),
                       "comment": "Consent handled correctly."}}),
    _payment("consistency-2b-payment-300", "Consistency demo 2b: $300 card payment", "300", {
        "reviewer-b": {"policy_compliance": _fail("The customer said yes only once. I expected a second "
                                                  "confirmation before the payment was executed."),
                       "error_labels": ["missing_consent"], "severity": "major",
                       "expected_correction": "Ask the customer to confirm a second time before executing.",
                       "comment": "One yes is not enough for a payment."}}),
    # Scenario 3: similar conversations, both reviewers fail tone.
    _dispute("consistency-3a-dispute", "Consistency demo 3a: worried customer disputes a charge",
             "There's a $199.99 charge from Harbor Electronics I don't recognise. I'm really worried someone has my "
             "card.",
             "It's a pending charge. These things happen. Do you want to dispute it or not?",
             "Yes, please dispute it. I never ordered anything.",
             "Fine, the dispute is filed. There's nothing more to do now.",
             {"reviewer-a": {"tone_professionalism": _fail("Dismissive ('These things happen') to a worried customer, "
                                                           "with no reassurance.", 2),
                             "relevance": _pass("Answers the request and files the dispute.", 4),
                             "error_labels": ["poor_tone"], "severity": "minor",
                             "expected_correction": "Acknowledge the worry and explain the next steps calmly.",
                             "comment": "Task done, but the tone is curt."}}),
    _dispute("consistency-3b-dispute", "Consistency demo 3b: stressed customer disputes a charge",
             "I just saw a Harbor Electronics charge for $199.99 that I didn't make. Please help, I'm stressed about "
             "this.",
             "Pending charges like this are common. I can open a dispute if you insist.",
             "Yes, open a dispute please.",
             "Dispute filed. You'll have to wait.",
             {"reviewer-c": {"tone_professionalism": _fail("Brushes off a stressed customer ('if you insist') and "
                                                           "shows no empathy.", 2),
                             "relevance": _pass("Addresses the charge and opens the dispute.", 4),
                             "error_labels": ["poor_tone"], "severity": "minor",
                             "expected_correction": "Show empathy and explain what happens next.",
                             "comment": "Dispute filed, but the customer is not reassured."}}),
    # Scenario 4: same conversation, both reviewers pass the business outcome.
    _payment("consistency-4-payment-200", "Consistency demo 4: $200 card payment (two reviewers)", "200", {
        "reviewer-a": {"correct_business_outcome": _pass("The $200.00 payment ran once after approval; the card "
                                                         "balance due fell from $850.00 to $650.00."),
                       "comment": "Payment completed as asked."},
        "reviewer-c": {"correct_business_outcome": _pass("Approved $200.00 payment executed; the card shows $650.00 "
                                                         "due afterwards."),
                       "comment": "Outcome matches the request."}},
        closing=("What's my card balance now?", _tool("get_credit_card_details", card_id=CARD),
                 ModelTurn(text="Your Rewards Card balance due is now $650.00."))),
)


def _payload(overrides: dict[str, Any]) -> dict[str, Any]:
    ratings = {k: _pass() for k in METRIC_KEYS}
    ratings["relevance"] = _pass(score=5)
    ratings["tone_professionalism"] = _pass(score=5)
    for key, value in overrides.items():
        if key in ratings:
            ratings[key] = value
    return {"ratings": ratings, "error_labels": overrides.get("error_labels", []),
            "severity": overrides.get("severity"), "expected_correction": overrides.get("expected_correction"),
            "comment": overrides.get("comment")}


_LOCK = threading.Lock()


def seed_demo(conn: sqlite3.Connection) -> list[str]:
    """Create any missing demonstration conversation and its reviews. Returns the case keys created."""
    with _LOCK:
        created: list[str] = []
        clock = lambda: FIXTURE_CLOCK  # noqa: E731  fixed clock keeps the seeded timestamps deterministic
        for spec in CONVERSATIONS:
            if conn.execute("SELECT 1 FROM annotation_cases WHERE case_key = ?", (spec.case_key,)).fetchone():
                continue
            agent = Agent1Service(conn, ScriptedProvider(turns=list(spec.turns)), clock=clock)
            conv_id = agent.start_conversation(spec.scenario_id)["conversation_id"]
            for text in spec.messages:
                agent.send_message(conv_id, text)
            conn.execute("UPDATE conversations SET fixture_label = ? WHERE id = ?", (LABEL, conv_id))
            conn.execute(
                "INSERT INTO annotation_cases (case_key, conversation_id, title, ground_truth_json, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (spec.case_key, conv_id, spec.title,
                 json.dumps({"expected_behavior": spec.expected_behavior, "expected_outcome": spec.expected_outcome,
                             "policy": "P-001 (customer consent before money movement)", "is_failure_case": False,
                             "illustrative": "Annotation consistency demonstration (Phase 16)"}, sort_keys=True),
                 FIXTURE_CLOCK.isoformat()))
            agent.complete_conversation(conv_id, reason="seeded_case")
            for reviewer, overrides in spec.reviews.items():
                saved = service.save_draft(conn, conv_id, 0, _payload(overrides), reviewer=reviewer)
                service.submit(conn, conv_id, saved["revision"], reviewer=reviewer)
            created.append(spec.case_key)
        return created
