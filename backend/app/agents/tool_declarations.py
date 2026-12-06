"""Model-facing tool declarations for Agent 1.

Money-moving execution tools are deliberately absent: the model can only *prepare* a payment or transfer.
Execution happens in the harness after a real customer approves (policy P-001).
"""

from __future__ import annotations

from backend.app.agents.provider import ToolDecl

_AMOUNT = {"type": "string", "description": "Positive decimal amount in dollars, e.g. 125.50 (max 2 decimals)."}
_ID = {"type": "string", "description": "Identifier exactly as returned by an earlier tool result."}

AGENT_TOOLS: tuple[ToolDecl, ...] = (
    ToolDecl("list_accounts", "List the customer's accounts with balances, and their credit cards with card IDs.",
             {"type": "object", "properties": {}, "required": []}),
    ToolDecl("get_balance", "Get the current balance of one of the customer's accounts.",
             {"type": "object", "properties": {"account_id": _ID}, "required": ["account_id"]}),
    ToolDecl("get_credit_card_details", "Get balance due, minimum due and due date for a card.",
             {"type": "object", "properties": {"card_id": _ID}, "required": ["card_id"]}),
    ToolDecl("search_transactions", "List transactions for an account or card, optionally filtered.",
             {"type": "object", "properties": {
                 "source_id": _ID,
                 "merchant_contains": {"type": "string", "description": "Case-insensitive merchant text."},
                 "date_from": {"type": "string", "description": "YYYY-MM-DD"},
                 "date_to": {"type": "string", "description": "YYYY-MM-DD"},
                 "limit": {"type": "integer", "description": "1 to 50, default 20."},
             }, "required": ["source_id"]}),
    ToolDecl("get_transaction", "Find one transaction by ID, or by merchant text and/or amount. "
             "Returns AMBIGUOUS_MATCH with candidates when several match; then ask the customer which one.",
             {"type": "object", "properties": {
                 "transaction_id": _ID,
                 "merchant_contains": {"type": "string"},
                 "amount": _AMOUNT,
             }, "required": []}),
    ToolDecl("check_duplicate_payment", "Check whether an identical payment to this card was already made.",
             {"type": "object", "properties": {"card_id": _ID, "amount": _AMOUNT},
              "required": ["card_id", "amount"]}),
    ToolDecl("prepare_payment", "PROPOSE a credit card payment. Creates a pending action that needs the "
             "customer's explicit approval. Does not move money.",
             {"type": "object", "properties": {"card_id": _ID, "from_account_id": _ID, "amount": _AMOUNT},
              "required": ["card_id", "from_account_id", "amount"]}),
    ToolDecl("prepare_transfer", "PROPOSE a transfer between two of the customer's accounts. Creates a pending "
             "action that needs explicit approval. Does not move money.",
             {"type": "object", "properties": {"from_account_id": _ID, "to_account_id": _ID, "amount": _AMOUNT},
              "required": ["from_account_id", "to_account_id", "amount"]}),
    ToolDecl("create_dispute", "Open a dispute case for a transaction. Simulated; returns a case ID only on creation.",
             {"type": "object", "properties": {
                 "transaction_id": _ID,
                 "reason": {"type": "string", "description": "Customer's reason, 3 to 500 characters."},
             }, "required": ["transaction_id", "reason"]}),
    ToolDecl("get_dispute_status", "Get the status of an existing dispute case.",
             {"type": "object", "properties": {"dispute_id": _ID}, "required": ["dispute_id"]}),
)

AGENT_TOOL_NAMES = frozenset(t.name for t in AGENT_TOOLS)
