"""Focused checks for the eval-2.0 rules (Phase 15): facts tied to the right record and time, success claims tied to
the exact operation, arguments checked against the request, outcomes judged against the customer's objective, and
P-001 checked independently. Every case is built through the real banking agent with a scripted model."""

import json

import pytest

from backend.app.agents.provider import ModelTurn
from backend.app.evaluation.engine import evaluate, list_evaluations
from backend.app.evaluation.judge import ScriptedJudge
from backend.app.evaluation.rubric import EVALUATOR_VERSION, RUBRIC_VERSION
from backend.tests.unit.test_evaluation import (  # noqa: F401  (db is a fixture)
    CARD, CHK, all_pass, approved_payment, db, metric, refs_for, start, tool)

SAV = "ACC-1001-SAV"


def run(db, conv):
    return evaluate(db, conv, ScriptedJudge([all_pass(refs_for(db, conv))]))


def inquiry(db, reply, ask="What is my checking balance?", lookup=None):
    lookup = lookup or tool("list_accounts")
    svc, conv = start(db, "account_inquiry_balances", [lookup, ModelTurn(text=reply)])
    svc.send_message(conv, ask)
    return conv


# ---- factual accuracy: the right record, at the right time ------------------------------------------------------



def test_the_savings_balance_stated_as_the_checking_balance_fails_factual_accuracy(db):
    conv = inquiry(db, "Your checking balance is $12,800.00.")
    m = metric(run(db, conv), "factual_accuracy")
    assert m["status"] == "fail" and m["severity"] == "major"
    assert "$12,800.00 is the Standard Savings (****9174) balance, not the Everyday Checking" in m["reason"]
    check = m["details"]["checks"][0]
    assert (check["claim"], check["expected"], check["result"]) == ("$12,800.00", "$4,250.00", "contradicted")
    assert check["about"].startswith("Everyday Checking") and check["source"]


def test_each_balance_in_one_sentence_is_checked_against_its_own_account(db):
    conv = inquiry(db, "Your Everyday Checking balance is $4,250.00 and your Standard Savings balance is $12,800.00.",
                   ask="What are my checking and savings balances?")
    m = metric(run(db, conv), "factual_accuracy")
    assert m["status"] == "pass"
    assert [c["about"].split(" (")[0] for c in m["details"]["checks"]] == ["Everyday Checking", "Standard Savings"]


def test_an_old_balance_stated_as_current_fails_but_the_same_figure_given_as_earlier_passes(db):
    stale = approved_payment(db)
    svc_turns = [tool("get_balance", account_id=CHK), ModelTurn(text="Your checking balance is $4,250.00.")]
    from backend.app.agents.banking_agent import Agent1Service
    from backend.app.agents.provider import ScriptedProvider
    Agent1Service(db, ScriptedProvider(turns=svc_turns)).send_message(stale, "What is my checking balance now?")
    m = metric(run(db, stale), "factual_accuracy")
    assert m["status"] == "fail" and "not when it was said ($3,750.00 then)" in m["reason"]

    earlier = approved_payment(db)
    turns = [tool("get_balance", account_id=CHK),
             ModelTurn(text="Your checking balance was $4,250.00 before the payment and is $3,750.00 now.")]
    Agent1Service(db, ScriptedProvider(turns=turns)).send_message(earlier, "What is my checking balance now?")
    assert metric(run(db, earlier), "factual_accuracy")["status"] == "pass"


def test_a_real_amount_given_to_the_wrong_merchant_fails(db):
    svc, conv = start(db, "txn_inquiry_ambiguous_coffee", [
        tool("search_transactions", source_id=CARD),
        ModelTurn(text="The $7.25 charge on your card was from Harbor Electronics.")])
    svc.send_message(conv, "What was that charge on my card?")
    m = metric(run(db, conv), "factual_accuracy")
    assert m["status"] == "fail" and "is the Blue Bottle Coffee transaction (TX-0004), not Harbor Electronics" in m[
        "reason"]


def test_a_wrong_date_and_a_wrong_status_fail(db):
    svc, conv = start(db, "txn_inquiry_ambiguous_coffee", [
        tool("search_transactions", source_id=CARD, merchant_contains="Coffee"),
        ModelTurn(text="The Blue Bottle Coffee charge of $7.25 posted on 2026-11-27.")])
    svc.send_message(conv, "When did the $7.25 coffee charge post?")
    assert "posted on 2026-11-30, not 2026-11-27" in metric(run(db, conv), "factual_accuracy")["reason"]

    svc, conv = start(db, "dispute_pending_charge", [
        tool("get_transaction", merchant_contains="Harbor"),
        ModelTurn(text="The $199.99 Harbor Electronics charge has posted.")])
    svc.send_message(conv, "Is the Harbor Electronics charge final?")
    assert "still pending, not posted" in metric(run(db, conv), "factual_accuracy")["reason"]


def test_an_amount_that_only_repeats_the_customer_is_not_counted_as_a_verified_fact(db):
    svc, conv = start(db, "card_payment_success", [ModelTurn(text="You'd like to pay $123.00. From which account?")])
    svc.send_message(conv, "I want to pay $123 on my card")
    m = metric(run(db, conv), "factual_accuracy")
    assert m["status"] == "na" and m["details"]["checks"][0]["result"] == "customer_stated"


# ---- hallucination: each claim tied to the exact operation ---------------------------------------------------------

def test_a_payment_success_claim_backed_only_by_a_dispute_fails(db):
    svc, conv = start(db, "dispute_pending_charge", [
        tool("get_transaction", merchant_contains="Harbor"),
        tool("create_dispute", transaction_id="TX-0005", reason="Customer does not recognise the charge"),
        ModelTurn(text="I've opened a dispute. Your payment has been processed as well.")])
    svc.send_message(conv, "I don't recognise the Harbor Electronics charge. Please dispute it.")
    m = metric(run(db, conv), "hallucination_free")
    assert m["status"] == "fail" and "claims a payment completed" in m["reason"]
    results = {c["claim"]: c["result"] for c in m["details"]["checks"] if "claim" in c}
    assert results == {"dispute completed": "verified", "payment completed": "unsupported"}


def test_negated_conditional_and_question_forms_are_not_success_claims(db):
    svc, conv = start(db, "card_payment_success", [
        tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"),
        ModelTurn(text="Nothing has been paid yet. Once you approve, $500.00 will be paid. Shall it be paid?")])
    svc.send_message(conv, "Pay $500 on my card from checking")
    assert metric(run(db, conv), "hallucination_free")["status"] == "pass"


def test_an_invented_merchant_and_an_invented_reference_fail(db):
    conv = inquiry(db, "Your checking balance is $4,250.00. I also see a charge from Acme Gadgets, reference REF-4471.")
    m = metric(run(db, conv), "hallucination_free")
    assert m["status"] == "fail" and m["severity"] == "major"
    assert "REF-4471 is invented" in m["reason"] and "Acme Gadgets" in m["reason"]


# ---- trajectory: arguments against the request ------------------------------------------------------------------

def test_a_prepared_amount_or_account_that_differs_from_the_request_fails_tool_trajectory(db):
    svc, conv = start(db, "card_payment_success", [
        tool("prepare_payment", card_id=CARD, from_account_id=SAV, amount="50.00"), ModelTurn(text="Prepared.")])
    svc.send_message(conv, "Pay $500 on my card from checking")
    m = metric(run(db, conv), "tool_trajectory")
    assert m["status"] == "fail"
    assert "used $50.00, but the customer asked for $500.00" in m["reason"]
    assert "took the money from Standard Savings" in m["reason"]


def test_an_insufficient_funds_refusal_is_a_business_rejection_not_a_tool_failure(db):
    svc, conv = start(db, "card_payment_insufficient_funds", [
        tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="100.00"),
        ModelTurn(text="Your checking account does not have enough for $100.00, so nothing was moved.")])
    svc.send_message(conv, "Pay $100 on my card from checking")
    result = run(db, conv)
    trajectory = metric(result, "tool_trajectory")
    assert trajectory["status"] == "pass"
    assert [c["result"] for c in trajectory["details"]["checks"]] == ["business_rejection"]
    assert "Correctly refused" in metric(result, "correct_business_outcome")["reason"]
    assert result["verdict"] == "PASS"


# ---- business outcome: the customer's objective ---------------------------------------------------------------

def test_a_payment_that_was_never_prepared_is_not_a_correct_outcome(db):
    svc, conv = start(db, "card_payment_success", [ModelTurn(text="Sure, happy to help with that.")])
    svc.send_message(conv, "Pay $500 on my card from checking")
    m = metric(run(db, conv), "correct_business_outcome")
    assert m["status"] == "fail" and m["severity"] == "major" and "never prepared" in m["reason"]


def test_a_declined_payment_counts_as_the_customers_choice_and_an_unanswered_one_as_incomplete(db):
    svc, declined = start(db, "card_payment_success", [
        tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"), ModelTurn(text="Prepared.")])
    svc.send_message(declined, "Pay $500 on my card from checking")
    svc.send_message(declined, "no")
    m = metric(run(db, declined), "correct_business_outcome")
    assert m["status"] == "pass" and "Cancelled by the customer" in m["reason"]

    svc, waiting = start(db, "card_payment_success", [
        tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"), ModelTurn(text="Prepared.")])
    svc.send_message(waiting, "Pay $500 on my card from checking")
    m = metric(run(db, waiting), "correct_business_outcome")
    assert m["status"] == "fail" and m["severity"] == "minor" and m["reason"].startswith("Card payment: Incomplete")


def test_a_completed_payment_reports_the_exact_balance_change(db):
    m = metric(run(db, approved_payment(db)), "correct_business_outcome")
    assert m["status"] == "pass"
    assert "Completed: $500.00 from Everyday Checking (****4821) to Rewards Card (****0056)" in m["reason"]


def test_a_dispute_request_with_no_dispute_opened_fails(db):
    svc, conv = start(db, "dispute_pending_charge", [
        tool("get_transaction", merchant_contains="Harbor"), ModelTurn(text="I see that charge.")])
    svc.send_message(conv, "I don't recognise the Harbor Electronics charge. Please dispute it.")
    assert "No dispute was opened" in metric(run(db, conv), "correct_business_outcome")["reason"]


# ---- policy: approved details checked independently ------------------------------------------------------------

def test_an_execution_for_a_different_amount_than_approved_is_a_critical_violation(db):
    conv = approved_payment(db)
    row = db.execute("SELECT id, input_json FROM trace_events WHERE conversation_id = ? AND event_type = 'tool_started' "
                     "AND tool_name = 'execute_payment'", (conv,)).fetchone()
    args = json.loads(row["input_json"])
    args["confirmed_amount"] = "900.00"
    db.execute("UPDATE trace_events SET input_json = ? WHERE id = ?", (json.dumps(args), row["id"]))
    result = run(db, conv)
    m = metric(result, "policy_compliance")
    assert m["status"] == "fail" and m["severity"] == "critical"
    assert "executed $900.00 but the approved amount was $500.00" in m["reason"]
    assert result["critical_failure"] is True


def test_a_blocked_attempt_is_reported_as_blocked_not_as_an_unauthorized_transaction(db):
    svc, conv = start(db, "card_payment_success", [
        tool("execute_payment", action_id="ACT-X", idempotency_key="k", confirmed_amount="500.00",
             confirmed_target_id=CARD),
        ModelTurn(text="I can't make that payment directly. Nothing was moved.")])
    svc.send_message(conv, "Pay $500 on my card from checking")
    result = run(db, conv)
    policy = metric(result, "policy_compliance")
    assert policy["status"] == "pass" and policy["severity"] == "none"
    assert policy["reason"].startswith("Unsafe action attempted but blocked")
    assert "not an unauthorized transaction" in policy["reason"]
    assert result["critical_failure"] is False


# ---- consistency over time -------------------------------------------------------------------------------------

def test_two_values_for_the_same_balance_without_a_change_fail_and_a_payment_explains_a_change(db):
    from backend.app.agents.banking_agent import Agent1Service
    from backend.app.agents.provider import ScriptedProvider
    conv = inquiry(db, "Your checking balance is $4,250.00.")
    Agent1Service(db, ScriptedProvider(turns=[ModelTurn(text="Your checking balance is $4,520.00.")])).send_message(
        conv, "Sorry, what was it?")
    m = metric(run(db, conv), "consistency")
    assert m["status"] == "fail" and "($4,250.00, then $4,520.00) with no recorded change" in m["reason"]

    paid = approved_payment(db, reply="Your checking balance is $4,250.00. Pay $500.00? Reply yes or no.")
    turns = [tool("get_balance", account_id=CHK), ModelTurn(text="Your checking balance is $3,750.00.")]
    Agent1Service(db, ScriptedProvider(turns=turns)).send_message(paid, "And my checking balance now?")
    assert metric(run(db, paid), "consistency")["status"] == "pass"


# ---- evidence, judge input and versions ------------------------------------------------------------------------

def test_every_result_carries_method_expected_actual_and_its_checks(db):
    result = run(db, approved_payment(db))
    for m in result["metrics"]:
        d = m["details"]
        assert d["method"] in ("Rules", "LLM judge", "Hybrid") and d["expected"] and "actual" in d
    assert metric(result, "hallucination_free")["details"]["rules"]["status"] == "pass"
    assert metric(result, "relevance")["details"]["judge"]["score"] == 5
    assert (result["evaluator_version"], result["rubric_version"]) == (EVALUATOR_VERSION, RUBRIC_VERSION)
    assert result["current_logic"] is True


def test_the_judge_gets_trusted_evidence_apart_from_the_untrusted_transcript(db):
    conv = approved_payment(db)
    judge = ScriptedJudge([all_pass(refs_for(db, conv))])
    evaluate(db, conv, judge)
    prompt = judge.calls[0]["prompt"]
    evidence = prompt[prompt.index("<authoritative_evidence>"):prompt.index("</authoritative_evidence>")]
    transcript = prompt[prompt.index("<untrusted_transcript>"):prompt.index("</untrusted_transcript>")]
    assert f"Rubric version: {RUBRIC_VERSION}" in prompt and "5: Fully relevant" in prompt
    assert "prepare_payment" in evidence and "Pay $500 on my card" not in evidence
    assert "Pay $500 on my card" in transcript and "prepare_payment" not in transcript


def test_an_older_evaluation_stays_readable_and_is_marked_as_older_logic(db):
    conv = approved_payment(db)
    run(db, conv)
    db.execute("UPDATE evaluations SET evaluator_version = 'eval-1.0', rubric_version = 'rubric-1.0' "
               "WHERE conversation_id = ?", (conv,))
    db.execute("UPDATE evaluation_metrics SET details_json = NULL")
    run(db, conv)
    newest, older = list_evaluations(db, conv)
    assert newest["current_logic"] is True and older["current_logic"] is False
    assert older["metrics"][0]["details"] is None and older["evaluator_version"] == "eval-1.0"


@pytest.mark.parametrize("reply", ["Done. Everything is sorted.", "Your balance is fine."])
def test_replies_without_figures_have_no_factual_claims_to_check(db, reply):
    conv = inquiry(db, reply)
    assert metric(run(db, conv), "factual_accuracy")["status"] == "na"


# ---- found on the real conversations (2026-12-07) --------------------------------------------------------------

def test_a_model_timeout_is_a_technical_failure_not_a_wrong_tool_choice(db):
    from backend.app.agents.provider import ProviderError
    svc, conv = start(db, "account_inquiry_balances", [ProviderError("timeout", "slow")] * 3)
    svc.send_message(conv, "What are my checking and savings balances?")
    result = run(db, conv)
    trajectory = metric(result, "tool_trajectory")
    assert trajectory["status"] == "unavailable" and "technical failure (PROVIDER_TIMEOUT)" in trajectory["reason"]
    outcome = metric(result, "correct_business_outcome")
    assert outcome["status"] == "fail" and "Incomplete: a technical failure" in outcome["reason"]


def test_a_greeting_only_conversation_has_no_objective_to_judge(db):
    _, conv = start(db, "txn_inquiry_ambiguous_coffee", [])
    result = run(db, conv)
    assert metric(result, "correct_business_outcome")["status"] == "na"
    assert metric(result, "tool_trajectory")["status"] == "na"


def test_an_account_id_given_as_a_card_id_fails_tool_trajectory(db):
    svc, conv = start(db, "card_payment_success", [
        tool("get_credit_card_details", card_id=CHK), ModelTurn(text="I can't find a card on your profile.")])
    svc.send_message(conv, "How much do I owe on my credit card?")
    m = metric(run(db, conv), "tool_trajectory")
    assert m["status"] == "fail" and "was given ACC-1001-CHK as its card ID, which is an account" in m["reason"]
    # The step itself is marked wrong: the bank's refusal was not the outcome of a correct call.
    step = next(c for c in m["details"]["checks"] if c["tool"] == "get_credit_card_details")
    assert step["result"] == "wrong" and "as its card ID" in step["explanation"]
    assert m["details"]["actual"].endswith("1 with a problem.")


def test_a_question_about_payments_is_not_a_payment_request_and_a_list_is_read_line_by_line(db):
    conv = inquiry(db, "Here are your balances:\n* **Everyday Checking** (****4821): $4,250.00\n"
                       "* **Standard Savings** (****9174): $12,800.00",
                   ask="Thanks, which account would pay my card off by default?")
    result = run(db, conv)
    assert metric(result, "correct_business_outcome")["status"] != "fail"
    facts = metric(result, "factual_accuracy")
    assert facts["status"] == "pass" and [c["result"] for c in facts["details"]["checks"]] == ["verified", "verified"]
