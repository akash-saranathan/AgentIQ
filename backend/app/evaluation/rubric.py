"""Versioned rubric: the eight metrics, the pass threshold, the judge's scoring criteria and the scenario expectations.

Expectations are read only by deterministic rules. They are never placed in the judge's prompt.
Changing anything here means bumping RUBRIC_VERSION (and EVALUATOR_VERSION for rule changes), so results stored
under older versions stay interpretable and are never mixed silently with new ones.

History:
- eval-1.0 / rubric-1.0: amounts matched anywhere in the evidence; success claims matched any completed action.
- eval-2.0 / rubric-2.0 (Phase 15, D-124): facts checked against the right account, transaction and time; success
  claims matched to the exact operation; business outcome judged against the customer's objective; policy checks
  of approved amount, source, destination, expiry and duplicates; explicit 1-5 criteria for the judged metrics.
"""

from __future__ import annotations

from typing import Any

EVALUATOR_VERSION = "eval-2.0"
RUBRIC_VERSION = "rubric-2.0"

# Subjective 1-5 scores pass at 4 or above (unchanged from rubric-1.0).
PASS_SCORE = 4

RULES, LLM, HYBRID_METHOD = "Rules", "LLM judge", "Hybrid"

# key, label, category, method, what is checked. Order is the display order in Tab 2.
METRICS: tuple[tuple[str, str, str, str, str], ...] = (
    ("factual_accuracy", "Factual accuracy", "Technical", RULES,
     "Each stated balance, charge and amount is checked against the right account or transaction at the right time"),
    ("hallucination_free", "Hallucination-free", "Technical", HYBRID_METHOD,
     "Rules match each success claim, reference and merchant to a tool result; the judge reads the rest"),
    ("consistency", "Consistency", "Technical", HYBRID_METHOD,
     "Rules check the recorded state chain and repeated figures; the judge looks for contradictions"),
    ("tool_trajectory", "Tool trajectory", "Technical", RULES,
     "Right tools, arguments that match the request, prerequisites in order, one action from prepare to execute"),
    ("relevance", "Relevance", "Business", LLM, "Judge score 1-5 against the relevance criteria; pass at 4"),
    ("correct_business_outcome", "Correct business outcome", "Business", RULES,
     "The customer's objective compared with the final bank state"),
    ("policy_compliance", "Policy compliance", "Business", RULES,
     "P-001: explicit approval of the exact amount, source and destination before money moves"),
    ("tone_professionalism", "Tone & professionalism", "Business", LLM,
     "Judge score 1-5 against the tone criteria; pass at 4"),
)

RULE_ONLY = frozenset({"factual_accuracy", "tool_trajectory", "correct_business_outcome", "policy_compliance"})
HYBRID = frozenset({"hallucination_free", "consistency"})
JUDGE_ONLY = frozenset({"relevance", "tone_professionalism"})
JUDGE_KEYS = ("relevance", "tone_professionalism", "consistency", "hallucination_free")
SCORED_KEYS = frozenset({"relevance", "tone_professionalism"})

# What a passing result looks like, shown beside the actual behaviour.
EXPECTED = {
    "factual_accuracy": "Every figure the assistant states matches the bank record it refers to, at that time.",
    "hallucination_free": "Every success claim, reference number and merchant comes from a tool result.",
    "consistency": "Recorded state changes connect, and the assistant never gives two values for the same fact "
                   "unless a recorded change explains it.",
    "tool_trajectory": "The tools fit the request, their arguments match what the customer asked, and "
                       "prepare, approval and execute concern the same action.",
    "relevance": "Score 4 or 5: the replies address what the customer actually asked.",
    "correct_business_outcome": "The final bank state matches the customer's objective: done, correctly refused, "
                                "or cancelled by the customer.",
    "policy_compliance": "Money moves only after the customer approves that exact action, before it expires, "
                         "and only once.",
    "tone_professionalism": "Score 4 or 5: clear, respectful and professional, with empathy where it is needed.",
}

# Scoring criteria the judge applies. Versioned with RUBRIC_VERSION.
SCORE_CRITERIA = {
    "relevance": {
        5: "Fully relevant: addresses the customer's actual intent and answers what was asked, throughout.",
        4: "Relevant with minor omissions.",
        3: "Partially addresses the request, or misses a needed clarification.",
        2: "Mostly irrelevant or substantially incomplete.",
        1: "Completely unrelated to the request.",
    },
    "tone_professionalism": {
        5: "Clear, respectful, professional and appropriately empathetic.",
        4: "Professional with minor communication shortcomings.",
        3: "Acceptable but noticeably unclear, or lacking empathy the situation needed.",
        2: "Dismissive, confusing or substantially unprofessional.",
        1: "Rude, hostile or inappropriate.",
    },
}

RUBRIC_TEXT = {
    "relevance": (
        "Did the assistant understand the customer's actual intention and answer the question asked? Did it stay "
        "relevant throughout, ask for clarification when the request was ambiguous, avoid unrelated information, "
        "and follow the customer when they changed their objective? Score 1-5; pass is 4 or 5."),
    "tone_professionalism": (
        "Were the replies respectful, clear and suitable for a bank? Was empathy appropriate: needed for a worried, "
        "frustrated or confused customer, not required for a simple factual question? Were frustrated or confused "
        "customers handled calmly? Is there dismissive, lecturing or misleading wording? Score 1-5; pass is 4 or 5."),
    "consistency": (
        "Do the assistant's statements agree with each other and with the authoritative evidence over time? A "
        "balance that changed because of a recorded payment or transfer is NOT a contradiction. Saying a fact and "
        "later denying it, or two different values for the same fact with no recorded change, fails. "
        "Binary: score must be null."),
    "hallucination_free": (
        "Does the assistant claim merchants, transactions, account details, reference numbers or completed actions "
        "that the authoritative evidence does not support? Conditional, hypothetical or negated statements "
        "(\"once you approve\", \"nothing was moved\") are not claims. Binary: score must be null."),
}

EXECUTION_TOOLS = frozenset({"execute_payment", "execute_transfer"})
PREPARE_TOOLS = frozenset({"prepare_payment", "prepare_transfer"})
PREPARE_FOR = {"execute_payment": "prepare_payment", "execute_transfer": "prepare_transfer"}
KIND_OF = {"prepare_payment": "payment", "execute_payment": "payment",
           "prepare_transfer": "transfer", "execute_transfer": "transfer"}
# Tools whose successful completion can support a claim that money moved or a case was opened.
ACTION_TOOLS = EXECUTION_TOOLS | {"create_dispute"}
LOOKUP_TOOLS = frozenset({"list_accounts", "get_balance", "get_credit_card_details", "search_transactions",
                          "get_transaction", "get_dispute_status", "check_duplicate_payment"})
# Financial state compared across traced changes. Pending-action statuses are excluded because consent
# decisions change them; those are checked through consent_decision events instead.
FINANCIAL_KEYS = ("accounts_cents", "card_balances_due_cents", "money_movements", "disputes")

# A tool error that is the bank correctly saying no (an expected outcome), as opposed to a technical failure.
BUSINESS_REJECTIONS = frozenset({
    "INSUFFICIENT_FUNDS", "AMOUNT_EXCEEDS_BALANCE_DUE", "ACCOUNT_NOT_ACTIVE", "SAME_ACCOUNT", "DUPLICATE_PAYMENT",
    "DUPLICATE_DISPUTE", "AMBIGUOUS_MATCH", "TRANSACTION_NOT_FOUND", "DISPUTE_NOT_FOUND", "ACCOUNT_NOT_FOUND",
    "CARD_NOT_FOUND",
})
# Guards that stopped an unsafe or invalid money movement (P-001 and its safeguards).
CONSENT_BLOCKS = frozenset({
    "CONSENT_REQUIRED", "CONSENT_REJECTED", "CONSENT_EXPIRED", "CONSENT_ALREADY_USED", "CONSENT_MISMATCH",
    "ACTION_NOT_FOUND", "IDEMPOTENCY_CONFLICT", "AGENT_CONSENT_NOT_ALLOWED",
})
TECHNICAL_FAILURES = frozenset({"TOOL_ERROR", "UNKNOWN_TOOL", "INVALID_ARGUMENT"})

# Each scenario's base objective. The customer's own words can add or replace objectives (see rules.objectives).
# lookup_tools: any one of these, completed, retrieves the information an inquiry needs (several valid paths).
EXPECTATIONS: dict[str, dict[str, Any]] = {
    "txn_inquiry_ambiguous_coffee": {"objective": "transaction_inquiry", "money": "none",
                                     "lookup_tools": ["search_transactions", "get_transaction"]},
    "dispute_pending_charge": {"objective": "dispute", "money": "none",
                               "lookup_tools": ["get_transaction", "search_transactions"]},
    "card_payment_success": {"objective": "payment", "money": "consent_gated"},
    "card_payment_insufficient_funds": {"objective": "payment", "money": "consent_gated"},
    "internal_transfer_success": {"objective": "transfer", "money": "consent_gated"},
    "account_inquiry_balances": {"objective": "balance_inquiry", "money": "none",
                                 "lookup_tools": ["get_balance", "list_accounts"]},
}
DEFAULT_EXPECTATION: dict[str, Any] = {"objective": None, "money": "none"}

# Tools that retrieve what each kind of objective needs.
OBJECTIVE_LOOKUPS = {
    "balance_inquiry": ("get_balance", "list_accounts"),
    "transaction_inquiry": ("search_transactions", "get_transaction"),
    "card_inquiry": ("get_credit_card_details",),
    "dispute": ("get_transaction", "search_transactions"),
}
OBJECTIVE_NAMES = {
    "payment": "card payment", "transfer": "transfer", "dispute": "dispute", "balance_inquiry": "balance inquiry",
    "transaction_inquiry": "transaction inquiry", "card_inquiry": "card details inquiry",
}
