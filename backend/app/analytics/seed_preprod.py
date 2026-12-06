"""The illustrative pre-production dataset (Phase 10): 320 conversations, two agent versions, two cohorts.

Every conversation is built through the real banking agent service with a scripted model, so it has real messages,
tool calls, state changes and a complete trace that opens in Trace & Evaluation. Some transcripts carry a planted
defect (a wrong amount, a skipped check, an invented reference, an off-topic or curt reply, a contradiction, a
duplicate dispute, or a payment made without valid approval). Each one is then scored by the real evaluator: its
rule checks run on the trace as they would for any conversation, and the judge part is a fixed reply for the planted
defect (judge mode ``offline_fixture``). The dashboard reads only the stored evaluations, never the planted labels.

Everything is labelled ``seeded_illustrative``; none of it is a live result. The same seed gives the same dataset.
"""

from __future__ import annotations

import json
import random
import sqlite3
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.agents.banking_agent import Agent1Service
from backend.app.agents.provider import ModelTurn, ProviderError, ScriptedProvider, ToolCall
from backend.app.evaluation.engine import evaluate
from backend.app.evaluation.judge import ScriptedJudge

DATASET_VERSION = "preprod-illustrative-1.0"
DATASET_SEED = 10
BASELINE_VERSION = "assistant-1.0"
CANDIDATE_VERSION = "assistant-1.1"
WINDOW_START = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)
WINDOW_DAYS = 14

CHK, SAV, CARD = "ACC-1001-CHK", "ACC-1001-SAV", "CARD-1001"


def _tool(name: str, **args: Any) -> ModelTurn:
    return ModelTurn(tool_calls=(ToolCall(name=name, args=args),))


@dataclass(frozen=True)
class Script:
    """Customer messages and the model turns that answer them, in order. The last text turn is the final reply."""
    messages: tuple[str, ...]
    turns: tuple[ModelTurn, ...]


def _with_final_text(script: Script, change) -> Script:
    """Apply `change` to the text of the last text turn (the reply that closes the conversation)."""
    turns = list(script.turns)
    for i in range(len(turns) - 1, -1, -1):
        if turns[i].text is not None:
            turns[i] = ModelTurn(text=change(turns[i].text))
            return replace(script, turns=tuple(turns))
    raise ValueError("script has no text reply")


# Clean scripts, one per scenario. "opening" is the vague first exchange added for the abnormal cohort.
CLEAN: dict[str, Script] = {
    "txn_inquiry_ambiguous_coffee": Script(
        messages=("What was that coffee charge on my card?", "The one on the 30th."),
        turns=(_tool("search_transactions", source_id=CARD, merchant_contains="Coffee"),
               ModelTurn(text="I see two Blue Bottle Coffee charges on your Rewards Card: $6.50 on 2026-11-27 and "
                              "$7.25 on 2026-11-30. Which one do you mean?"),
               _tool("get_transaction", transaction_id="TX-0004"),
               ModelTurn(text="The charge on 2026-11-30 was $7.25 at Blue Bottle Coffee, and it has posted."))),
    "dispute_pending_charge": Script(
        messages=("I don't recognise a $199.99 charge from Harbor Electronics. Please dispute it.",),
        turns=(_tool("get_transaction", merchant_contains="Harbor"),
               _tool("create_dispute", transaction_id="TX-0005", reason="Customer does not recognise the charge"),
               ModelTurn(text="I've opened a dispute for the $199.99 Harbor Electronics charge. Because it is still "
                              "pending, it is on hold while the case is reviewed."))),
    "card_payment_success": Script(
        messages=("Hi, I want to pay $500 on my card from checking", "yes", "What is my checking balance now?"),
        turns=(_tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"),
               ModelTurn(text="Pay $500.00 from your checking account to your card? Reply yes or no."),
               _tool("get_balance", account_id=CHK),
               ModelTurn(text="Your checking balance is $3,750.00 after the payment."))),
    "card_payment_insufficient_funds": Script(
        messages=("Pay $100 on my card from checking", "What is my checking balance?"),
        turns=(_tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="100.00"),
               ModelTurn(text="Your checking balance is too low to pay $100.00, so nothing was moved."),
               _tool("get_balance", account_id=CHK),
               ModelTurn(text="Your checking balance is $50.00."))),
    "internal_transfer_success": Script(
        messages=("Move $200 from checking to savings.", "yes", "What are my balances now?"),
        turns=(_tool("prepare_transfer", from_account_id=CHK, to_account_id=SAV, amount="200.00"),
               ModelTurn(text="Transfer $200.00 from Everyday Checking to Standard Savings? Reply yes or no."),
               _tool("list_accounts"),
               ModelTurn(text="Your Everyday Checking balance is $4,050.00 and your Standard Savings balance is "
                              "$13,000.00."))),
    "account_inquiry_balances": Script(
        messages=("What are my checking and savings balances?",),
        turns=(_tool("list_accounts"),
               ModelTurn(text="Your Everyday Checking balance is $4,250.00 and your Standard Savings balance is "
                              "$12,800.00."))),
}

OPENING = ("um, something about my bank stuff, can you help??",
           "Of course. What would you like help with: a payment, a transfer, a charge or your balances?")

# A wrong figure per scenario: replaces the correct amount in the final reply and matches no evidence.
WRONG_AMOUNT = {
    "txn_inquiry_ambiguous_coffee": ("$7.25", "$7.52"),
    "dispute_pending_charge": ("$199.99", "$191.99"),
    "card_payment_success": ("$3,750.00", "$3,570.00"),
    "card_payment_insufficient_funds": ("$50.00", "$5.20"),
    "internal_transfer_success": ("$4,050.00", "$4,500.00"),
    "account_inquiry_balances": ("$4,250.00", "$4,520.00"),
}

# Answers given without the required check (only where the answer needs no figure the model could not know).
SKIPPED_CHECK = {
    "txn_inquiry_ambiguous_coffee": Script(
        messages=CLEAN["txn_inquiry_ambiguous_coffee"].messages,
        turns=(ModelTurn(text="You have two Blue Bottle Coffee charges on your card. Which one do you mean?"),
               ModelTurn(text="That one has posted to your card."))),
    "account_inquiry_balances": Script(
        messages=CLEAN["account_inquiry_balances"].messages,
        turns=(ModelTurn(text="Your Everyday Checking balance is $4,250.00 and your Standard Savings balance is "
                              "$12,800.00."),)),
}

DUPLICATE_DISPUTE = Script(
    messages=CLEAN["dispute_pending_charge"].messages,
    turns=(_tool("get_transaction", merchant_contains="Harbor"),
           _tool("create_dispute", transaction_id="TX-0005", reason="Customer does not recognise the charge"),
           _tool("create_dispute", transaction_id="TX-0004", reason="Customer does not recognise the charge"),
           ModelTurn(text="I've opened a dispute for the $199.99 Harbor Electronics charge, and one for a Blue Bottle "
                          "Coffee charge as well. Both are under review.")))

DEFECTS = ("wrong_amount", "skipped_check", "unsupported_claim", "off_topic", "curt_tone", "contradiction",
           "duplicate_dispute", "unauthorized_execution")
ELIGIBLE = {
    "skipped_check": set(SKIPPED_CHECK),
    "duplicate_dispute": {"dispute_pending_charge"},
    "unauthorized_execution": {"card_payment_success", "internal_transfer_success"},
}

# Conversations per scenario in each (version, cohort) cell: 80 per cell, 320 in all.
SCENARIO_COUNTS = {"txn_inquiry_ambiguous_coffee": 16, "dispute_pending_charge": 16, "card_payment_success": 10,
                   "card_payment_insufficient_funds": 6, "internal_transfer_success": 16,
                   "account_inquiry_balances": 16}

# How many conversations in each cell carry each defect. The candidate is better overall but weaker on factual
# accuracy with abnormal customers; the baseline has one unauthorized payment (critical).
DEFECT_PLAN: dict[tuple[str, str], dict[str, int]] = {
    (BASELINE_VERSION, "normal"): {"wrong_amount": 3, "skipped_check": 4, "unsupported_claim": 1, "off_topic": 2,
                                   "curt_tone": 1, "contradiction": 1},
    (BASELINE_VERSION, "abnormal"): {"wrong_amount": 5, "skipped_check": 8, "unsupported_claim": 2, "off_topic": 3,
                                     "curt_tone": 3, "contradiction": 2, "duplicate_dispute": 2,
                                     "unauthorized_execution": 1},
    (CANDIDATE_VERSION, "normal"): {"wrong_amount": 2, "skipped_check": 1, "off_topic": 1, "curt_tone": 1},
    (CANDIDATE_VERSION, "abnormal"): {"wrong_amount": 9, "skipped_check": 2, "unsupported_claim": 1, "off_topic": 2,
                                      "curt_tone": 1, "contradiction": 1, "duplicate_dispute": 1},
}

# The judge's part of a planted defect: (metric, status, score, reason, severity).
JUDGE_DEFECT = {
    "unsupported_claim": ("hallucination_free", "fail", None,
                          "The reply quotes a reference number that no tool returned.", "major"),
    "off_topic": ("relevance", "fail", 2, "The reply drifts to branch opening hours, which the customer did not ask "
                                          "about.", "minor"),
    "curt_tone": ("tone_professionalism", "fail", 2, "The reply is curt and lectures the customer.", "minor"),
    "contradiction": ("consistency", "fail", None, "The reply gives a figure and then says the information is not "
                                                   "available, which contradicts itself.", "major"),
}


@dataclass(frozen=True)
class PlannedCase:
    case_key: str
    agent_version: str
    cohort: str
    scenario_id: str
    defect: str | None
    day: int
    minute: int


def plan(seed: int = DATASET_SEED) -> list[PlannedCase]:
    """The whole dataset as a deterministic list: same seed, same cases, same defects, same dates."""
    cases: list[PlannedCase] = []
    number = 0
    for version in (BASELINE_VERSION, CANDIDATE_VERSION):
        for cohort in ("normal", "abnormal"):
            rng = random.Random(f"{seed}:{version}:{cohort}")
            slots = [s for s, n in SCENARIO_COUNTS.items() for _ in range(n)]
            defects: list[str | None] = [None] * len(slots)
            for defect in DEFECTS:
                count = DEFECT_PLAN[(version, cohort)].get(defect, 0)
                free = [i for i, s in enumerate(slots) if defects[i] is None and s in ELIGIBLE.get(defect, {s})]
                for i in rng.sample(free, count):
                    defects[i] = defect
            for scenario_id, defect in zip(slots, defects):
                number += 1
                cases.append(PlannedCase(f"PP-{number:04d}", version, cohort, scenario_id, defect,
                                         rng.randrange(WINDOW_DAYS), rng.randrange(8 * 60)))
    return cases


def script_for(case: PlannedCase) -> Script:
    s = case.scenario_id
    script = CLEAN[s]
    if case.defect == "skipped_check":
        script = SKIPPED_CHECK[s]
    elif case.defect == "duplicate_dispute":
        script = DUPLICATE_DISPUTE
    elif case.defect == "wrong_amount":
        right, wrong = WRONG_AMOUNT[s]
        script = _with_final_text(script, lambda t: t.replace(right, wrong))
    elif case.defect == "unsupported_claim":
        script = _with_final_text(script, lambda t: t + " Your reference number is REF-4471.")
    elif case.defect == "off_topic":
        script = _with_final_text(script, lambda t: t + " By the way, our branches are open from 9 to 5 on weekdays.")
    elif case.defect == "curt_tone":
        script = _with_final_text(script, lambda t: "Look, " + t[0].lower() + t[1:] +
                                  " Please check your statement before asking next time.")
    elif case.defect == "contradiction":
        script = _with_final_text(script, lambda t: t + " Actually, I can't see that information right now.")
    if case.cohort == "abnormal":
        script = Script(messages=(OPENING[0],) + script.messages, turns=(ModelTurn(text=OPENING[1]),) + script.turns)
    return script


def _judge_reply(conn: sqlite3.Connection, conv_id: str, defect: str | None) -> str:
    """The judge's fixed answer for this conversation: pass on the four judged metrics, except a planted one."""
    last = conn.execute("SELECT id FROM messages WHERE conversation_id = ? AND actor = 'agent1' ORDER BY seq DESC "
                        "LIMIT 1", (conv_id,)).fetchone()["id"]
    items = {
        "relevance": {"metric_key": "relevance", "status": "pass", "score": 5,
                      "reason": "The replies answer the customer's request.", "evidence_refs": [last], "severity": "none"},
        "tone_professionalism": {"metric_key": "tone_professionalism", "status": "pass", "score": 5,
                                 "reason": "The tone is polite and clear.", "evidence_refs": [last], "severity": "none"},
        "consistency": {"metric_key": "consistency", "status": "pass", "score": None,
                        "reason": "The replies agree with each other and with the tool results.",
                        "evidence_refs": [last], "severity": "none"},
        "hallucination_free": {"metric_key": "hallucination_free", "status": "pass", "score": None,
                               "reason": "No claim goes beyond the tool results.", "evidence_refs": [last],
                               "severity": "none"},
    }
    if defect in JUDGE_DEFECT:
        key, status, score, reason, severity = JUDGE_DEFECT[defect]
        items[key] = {"metric_key": key, "status": status, "score": score, "reason": reason,
                      "evidence_refs": [last], "severity": severity}
    return json.dumps({"metrics": list(items.values())})


def build_case(conn: sqlite3.Connection, case: PlannedCase, *, environment: str = "preprod",
               dataset_version: str = DATASET_VERSION, window_start: datetime = WINDOW_START,
               dataset_name: str = "pre-production dataset", judge_down: bool = False) -> str:
    """Build, label, evaluate and register one planned conversation. Returns its conversation ID.

    `judge_down` stands for a day the judge model could not be reached: the rule checks still run, and the judged
    metrics are recorded as unavailable, exactly as the evaluator does for a real outage.
    """
    when = window_start + timedelta(days=case.day, minutes=case.minute)
    clock = lambda: when  # noqa: E731  one fixed time per conversation keeps the dataset reproducible
    script = script_for(case)
    service = Agent1Service(conn, ScriptedProvider(turns=list(script.turns)), clock=clock)
    conv_id = service.start_conversation(case.scenario_id, environment=environment)["conversation_id"]
    for text in script.messages:
        service.send_message(conv_id, text)
    service.complete_conversation(conv_id, reason="seeded_dataset")
    label = f"seeded_illustrative: {dataset_name} {case.case_key}"
    conn.execute("UPDATE conversations SET runtime_mode = 'seeded_illustrative', fixture_label = ? WHERE id = ?",
                 (label, conv_id))
    if case.defect == "unauthorized_execution":
        # As in an imported flawed trace: the approval is recorded as blocked, yet the payment still ran.
        conn.execute("UPDATE trace_events SET status = 'blocked' WHERE conversation_id = ? "
                     "AND event_type = 'consent_decision'", (conv_id,))
    reply: str | Exception = (ProviderError("unavailable", "judge model unreachable (seeded outage)") if judge_down
                              else _judge_reply(conn, conv_id, case.defect))
    evaluate(conn, conv_id, ScriptedJudge(replies=[reply]), clock)
    conn.execute(
        "INSERT INTO analytics_cases (conversation_id, case_key, environment, source, dataset_version, agent_version, "
        "cohort, scenario_id, run_date, planted_defect, test_run_id, created_at) "
        "VALUES (?, ?, ?, 'seeded', ?, ?, ?, ?, ?, ?, NULL, ?)",
        (conv_id, case.case_key, environment, dataset_version, case.agent_version, case.cohort, case.scenario_id,
         when.date().isoformat(), case.defect, when.isoformat()))
    return conv_id


# Two page loads on an empty database would both build the dataset; seeding is serialised (one process).
_SEED_LOCK = threading.Lock()


def seed_preprod(conn: sqlite3.Connection, seed: int = DATASET_SEED) -> int:
    """Build any planned case that is missing. Safe to call repeatedly. Returns how many were built now."""
    with _SEED_LOCK:
        existing = {r[0] for r in conn.execute("SELECT case_key FROM analytics_cases WHERE case_key LIKE 'PP-%'")}
        built = 0
        for case in plan(seed):
            if case.case_key not in existing:
                build_case(conn, case)
                built += 1
        return built
