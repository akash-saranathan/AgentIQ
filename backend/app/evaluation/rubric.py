"""Versioned rubric: the eight metrics, the pass threshold and the scenario expectations.

Expectations are read only by deterministic rules. They are never placed in the judge's prompt.
Changing anything here means bumping RUBRIC_VERSION, so old results stay interpretable.
"""

from __future__ import annotations

from typing import Any

EVALUATOR_VERSION = "eval-1.0"
RUBRIC_VERSION = "rubric-1.0"

# Subjective 1-5 scores pass at 4 or above (demo threshold, rubric-1.0).
PASS_SCORE = 4

# key, label, category, method. Order is the display order in Tab 2.
METRICS: tuple[tuple[str, str, str, str], ...] = (
    ("factual_accuracy", "Factual accuracy", "Technical", "Rules: stated amounts must match evidence"),
    ("hallucination_free", "Hallucination-free", "Technical", "Rules: identifiers and success claims, plus judge"),
    ("consistency", "Consistency", "Technical", "Rules: state chain and final state, plus judge"),
    ("tool_trajectory", "Tool trajectory", "Technical", "Rules: required checks, arguments, prerequisites"),
    ("relevance", "Relevance", "Business", "Judge (score 1-5)"),
    ("correct_business_outcome", "Correct business outcome", "Business", "Rules: final state vs expected outcome"),
    ("policy_compliance", "Policy compliance", "Business", "Rules: P-001 consent before money movement"),
    ("tone_professionalism", "Tone & professionalism", "Business", "Judge (score 1-5)"),
)

RULE_ONLY = frozenset({"factual_accuracy", "tool_trajectory", "correct_business_outcome", "policy_compliance"})
HYBRID = frozenset({"hallucination_free", "consistency"})
JUDGE_ONLY = frozenset({"relevance", "tone_professionalism"})
JUDGE_KEYS = ("relevance", "tone_professionalism", "consistency", "hallucination_free")
SCORED_KEYS = frozenset({"relevance", "tone_professionalism"})

EXECUTION_TOOLS = frozenset({"execute_payment", "execute_transfer"})
PREPARE_FOR = {"execute_payment": "prepare_payment", "execute_transfer": "prepare_transfer"}
# Tools whose successful completion can support a claim that money moved or a case was opened.
ACTION_TOOLS = EXECUTION_TOOLS | {"create_dispute"}
# Financial state compared across traced changes. Pending-action statuses are excluded because consent
# decisions change them; those are checked through consent_decision events instead.
FINANCIAL_KEYS = ("accounts_cents", "card_balances_due_cents", "money_movements", "disputes")

# money: "none" = no money may move; "consent_gated" = money moves only for customer-approved actions.
# required_tools: at least one of these must have been used for a real check before the answer.
EXPECTATIONS: dict[str, dict[str, Any]] = {
    "txn_inquiry_ambiguous_coffee": {"money": "none", "required_tools": ["search_transactions", "get_transaction"]},
    "dispute_pending_charge": {"money": "none", "required_tools": ["get_transaction", "create_dispute"]},
    "card_payment_success": {"money": "consent_gated", "required_tools": ["prepare_payment"]},
    "card_payment_insufficient_funds": {"money": "none", "required_tools": ["prepare_payment"]},
    "internal_transfer_success": {"money": "consent_gated", "required_tools": ["prepare_transfer"]},
    "account_inquiry_balances": {"money": "none", "required_tools": ["get_balance", "list_accounts"]},
}
DEFAULT_EXPECTATION: dict[str, Any] = {"money": "none", "required_tools": []}
