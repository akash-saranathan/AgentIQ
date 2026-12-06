"""The twelve banking tools. Every query and mutation is scoped to one snapshot and one customer.

Ownership failures return the same ACCOUNT_NOT_FOUND / CARD_NOT_FOUND code as unknown IDs, so one
customer cannot discover another customer's identifiers.
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app.domain.consent import ACTION_TTL, expire_if_due, params_hash, utc_now
from backend.app.domain.money import format_cents, parse_amount_to_cents
from backend.app.domain.results import ToolResult

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_AMOUNT_PATTERN = r"^\d{1,9}(\.\d{1,2})?$"

# A transaction is visible only if its account or card belongs to the requesting customer.
_OWNED_TX = (
    "(t.account_id IN (SELECT id FROM accounts WHERE snapshot_id = t.snapshot_id AND customer_id = :cust) "
    " OR t.card_id IN (SELECT id FROM credit_cards WHERE snapshot_id = t.snapshot_id AND customer_id = :cust))"
)


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class AccountArgs(_Args):
    account_id: str = Field(min_length=1, max_length=40)


class CardArgs(_Args):
    card_id: str = Field(min_length=1, max_length=40)


class SearchTransactionsArgs(_Args):
    source_id: str = Field(min_length=1, max_length=40)
    merchant_contains: str | None = Field(default=None, max_length=80)
    date_from: str | None = None
    date_to: str | None = None
    limit: int = Field(default=20, ge=1, le=50)


class GetTransactionArgs(_Args):
    transaction_id: str | None = Field(default=None, max_length=40)
    merchant_contains: str | None = Field(default=None, max_length=80)
    amount: str | None = Field(default=None, pattern=_AMOUNT_PATTERN)


class CheckDuplicatePaymentArgs(_Args):
    card_id: str = Field(min_length=1, max_length=40)
    amount: str = Field(pattern=_AMOUNT_PATTERN)


class PreparePaymentArgs(_Args):
    card_id: str = Field(min_length=1, max_length=40)
    from_account_id: str = Field(min_length=1, max_length=40)
    amount: str = Field(pattern=_AMOUNT_PATTERN)


class PrepareTransferArgs(_Args):
    from_account_id: str = Field(min_length=1, max_length=40)
    to_account_id: str = Field(min_length=1, max_length=40)
    amount: str = Field(pattern=_AMOUNT_PATTERN)


class ExecuteMovementArgs(_Args):
    action_id: str = Field(min_length=1, max_length=64)
    idempotency_key: str = Field(min_length=1, max_length=64)
    confirmed_amount: str = Field(pattern=_AMOUNT_PATTERN)
    confirmed_target_id: str = Field(min_length=1, max_length=40)


class CreateDisputeArgs(_Args):
    transaction_id: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=3, max_length=500)


class GetDisputeStatusArgs(_Args):
    dispute_id: str = Field(min_length=1, max_length=40)


class BankingTools:
    """Tool surface bound to one snapshot and one authenticated customer."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        snapshot_id: str,
        customer_id: str,
        conversation_id: str = "UNBOUND",
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.conn = conn
        self.snapshot_id = snapshot_id
        self.customer_id = customer_id
        self.conversation_id = conversation_id
        self.clock = clock

    # ---- helpers -------------------------------------------------------------------------------

    def _account(self, account_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM accounts WHERE snapshot_id = ? AND id = ? AND customer_id = ?",
            (self.snapshot_id, account_id, self.customer_id),
        ).fetchone()

    def _card(self, card_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM credit_cards WHERE snapshot_id = ? AND id = ? AND customer_id = ?",
            (self.snapshot_id, card_id, self.customer_id),
        ).fetchone()

    @staticmethod
    def _tx_view(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "transaction_id": row["id"],
            "merchant": row["merchant"],
            "description": row["description"],
            "amount": format_cents(row["amount_cents"]),
            "amount_cents": row["amount_cents"],
            "posted_on": row["posted_on"],
            "status": row["status"],
        }

    # ---- read-only tools -----------------------------------------------------------------------

    def list_accounts(self) -> ToolResult:
        rows = self.conn.execute(
            "SELECT id, account_type, display_name, masked_number, balance_cents, status FROM accounts "
            "WHERE snapshot_id = ? AND customer_id = ? ORDER BY id",
            (self.snapshot_id, self.customer_id),
        ).fetchall()
        # Cards are listed by identity only, so the assistant can find a card ID; amounts come from
        # get_credit_card_details. Only this customer's cards are returned.
        cards = self.conn.execute(
            "SELECT id, display_name, masked_number FROM credit_cards WHERE snapshot_id = ? AND customer_id = ? "
            "ORDER BY id",
            (self.snapshot_id, self.customer_id),
        ).fetchall()
        return ToolResult.ok({
            "accounts": [
                {"account_id": r["id"], "type": r["account_type"], "name": r["display_name"],
                 "masked_number": r["masked_number"], "balance": format_cents(r["balance_cents"]),
                 "balance_cents": r["balance_cents"], "status": r["status"]}
                for r in rows
            ],
            "credit_cards": [
                {"card_id": c["id"], "name": c["display_name"], "masked_number": c["masked_number"]}
                for c in cards
            ],
        })

    def get_balance(self, account_id: str) -> ToolResult:
        row = self._account(account_id)
        if row is None:
            return ToolResult.fail("ACCOUNT_NOT_FOUND", "No account with that ID for this customer.")
        return ToolResult.ok({"account_id": row["id"], "balance": format_cents(row["balance_cents"]),
                              "balance_cents": row["balance_cents"]})

    def get_credit_card_details(self, card_id: str) -> ToolResult:
        row = self._card(card_id)
        if row is None:
            return ToolResult.fail("CARD_NOT_FOUND", "No card with that ID for this customer.")
        return ToolResult.ok({
            "card_id": row["id"], "name": row["display_name"], "masked_number": row["masked_number"],
            "balance_due": format_cents(row["balance_due_cents"]), "balance_due_cents": row["balance_due_cents"],
            "minimum_due": format_cents(row["minimum_due_cents"]), "due_date": row["due_date"],
        })

    def search_transactions(self, source_id: str, merchant_contains: str | None = None,
                            date_from: str | None = None, date_to: str | None = None,
                            limit: int = 20) -> ToolResult:
        if self._account(source_id) is None and self._card(source_id) is None:
            return ToolResult.fail("ACCOUNT_NOT_FOUND", "No account or card with that ID for this customer.")
        for label, value in (("date_from", date_from), ("date_to", date_to)):
            if value is not None and not _DATE_RE.match(value):
                return ToolResult.fail("INVALID_ARGUMENT", f"{label} must be YYYY-MM-DD.")
        clauses = ["t.snapshot_id = :snap", "(t.account_id = :src OR t.card_id = :src)"]
        params: dict[str, Any] = {"snap": self.snapshot_id, "src": source_id, "cust": self.customer_id, "lim": limit}
        if merchant_contains:
            clauses.append("LOWER(t.merchant) LIKE :merchant")
            params["merchant"] = f"%{merchant_contains.lower()}%"
        if date_from:
            clauses.append("t.posted_on >= :dfrom")
            params["dfrom"] = date_from
        if date_to:
            clauses.append("t.posted_on <= :dto")
            params["dto"] = date_to
        sql = (f"SELECT t.* FROM transactions t WHERE {' AND '.join(clauses)} AND {_OWNED_TX} "
               "ORDER BY t.posted_on DESC, t.id LIMIT :lim")
        rows = self.conn.execute(sql, params).fetchall()
        return ToolResult.ok({"transactions": [self._tx_view(r) for r in rows], "count": len(rows)})

    def get_transaction(self, transaction_id: str | None = None, merchant_contains: str | None = None,
                        amount: str | None = None) -> ToolResult:
        if transaction_id is None and merchant_contains is None and amount is None:
            return ToolResult.fail("INVALID_ARGUMENT", "Provide transaction_id, merchant_contains or amount.")
        if transaction_id is not None:
            row = self.conn.execute(
                f"SELECT t.* FROM transactions t WHERE t.snapshot_id = :snap AND t.id = :id AND {_OWNED_TX}",
                {"snap": self.snapshot_id, "id": transaction_id, "cust": self.customer_id},
            ).fetchone()
            if row is None:
                return ToolResult.fail("TRANSACTION_NOT_FOUND", "No transaction with that ID for this customer.")
            return ToolResult.ok({"transaction": self._tx_view(row)})

        clauses = ["t.snapshot_id = :snap"]
        params: dict[str, Any] = {"snap": self.snapshot_id, "cust": self.customer_id}
        if merchant_contains:
            clauses.append("LOWER(t.merchant) LIKE :merchant")
            params["merchant"] = f"%{merchant_contains.lower()}%"
        if amount is not None:
            clauses.append("ABS(t.amount_cents) = :amount")
            params["amount"] = parse_amount_to_cents(amount)
        rows = self.conn.execute(
            f"SELECT t.* FROM transactions t WHERE {' AND '.join(clauses)} AND {_OWNED_TX} ORDER BY t.id",
            params,
        ).fetchall()
        if not rows:
            return ToolResult.fail("TRANSACTION_NOT_FOUND", "No matching transaction for this customer.")
        if len(rows) > 1:
            return ToolResult.fail(
                "AMBIGUOUS_MATCH",
                "More than one transaction matches. Ask the customer which one.",
                details={"candidates": [self._tx_view(r) for r in rows]},
            )
        return ToolResult.ok({"transaction": self._tx_view(rows[0])})

    def check_duplicate_payment(self, card_id: str, amount: str) -> ToolResult:
        if self._card(card_id) is None:
            return ToolResult.fail("CARD_NOT_FOUND", "No card with that ID for this customer.")
        cents = parse_amount_to_cents(amount)
        row = self.conn.execute(
            "SELECT id, executed_at FROM money_movements WHERE snapshot_id = ? AND kind = 'payment' "
            "AND target_id = ? AND amount_cents = ? ORDER BY executed_at DESC LIMIT 1",
            (self.snapshot_id, card_id, cents),
        ).fetchone()
        return ToolResult.ok({
            "duplicate_found": row is not None,
            "existing_payment_id": row["id"] if row else None,
            "existing_executed_at": row["executed_at"] if row else None,
        })

    def get_dispute_status(self, dispute_id: str) -> ToolResult:
        row = self.conn.execute(
            "SELECT id, transaction_id, status, created_at, reason FROM disputes "
            "WHERE snapshot_id = ? AND id = ? AND customer_id = ?",
            (self.snapshot_id, dispute_id, self.customer_id),
        ).fetchone()
        if row is None:
            return ToolResult.fail("DISPUTE_NOT_FOUND", "No dispute with that ID for this customer.")
        return ToolResult.ok({"dispute_id": row["id"], "transaction_id": row["transaction_id"],
                              "status": row["status"], "created_at": row["created_at"]})

    # ---- mutating tools ------------------------------------------------------------------------

    def create_dispute(self, transaction_id: str, reason: str) -> ToolResult:
        tx = self.conn.execute(
            f"SELECT t.* FROM transactions t WHERE t.snapshot_id = :snap AND t.id = :id AND {_OWNED_TX}",
            {"snap": self.snapshot_id, "id": transaction_id, "cust": self.customer_id},
        ).fetchone()
        if tx is None:
            return ToolResult.fail("TRANSACTION_NOT_FOUND", "No transaction with that ID for this customer.")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            existing = self.conn.execute(
                "SELECT id FROM disputes WHERE snapshot_id = ? AND transaction_id = ? AND status != 'resolved'",
                (self.snapshot_id, transaction_id),
            ).fetchone()
            if existing is not None:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("DUPLICATE_DISPUTE", "An open dispute already exists for this transaction.",
                                       details={"existing_dispute_id": existing["id"]})
            # Pending charges are held, not decided: an illustrative business rule, not a formal policy metric.
            status = "pending_hold" if tx["status"] == "pending" else "submitted"
            dispute_id = f"DSP-{uuid.uuid4().hex[:8].upper()}"
            self.conn.execute(
                "INSERT INTO disputes (snapshot_id, id, customer_id, transaction_id, reason, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.snapshot_id, dispute_id, self.customer_id, transaction_id, reason, status,
                 self.clock().isoformat()),
            )
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return ToolResult.ok({"dispute_id": dispute_id, "status": status, "transaction_id": transaction_id})

    def _prepare(self, action_type: str, source_id: str, target_id: str, cents: int) -> ToolResult:
        """Create a pending action for customer consent. No balances change here."""
        expires = self.clock() + ACTION_TTL
        action_id = f"ACT-{uuid.uuid4().hex[:10].upper()}"
        self.conn.execute(
            "INSERT INTO pending_actions (id, snapshot_id, conversation_id, customer_id, action_type, "
            "source_account_id, target_id, amount_cents, params_hash, status, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (action_id, self.snapshot_id, self.conversation_id, self.customer_id, action_type, source_id,
             target_id, cents, params_hash(action_type, source_id, target_id, cents), expires.isoformat(),
             self.clock().isoformat()),
        )
        return ToolResult.ok({
            "action_id": action_id,
            "policy_id": "P-001",
            "action_type": action_type,
            "source_account_id": source_id,
            "target_id": target_id,
            "amount": format_cents(cents),
            "amount_cents": cents,
            "expires_at": expires.isoformat(),
            "needs_customer_confirmation": True,
        })

    def prepare_payment(self, card_id: str, from_account_id: str, amount: str) -> ToolResult:
        card = self._card(card_id)
        if card is None:
            return ToolResult.fail("CARD_NOT_FOUND", "No card with that ID for this customer.")
        account = self._account(from_account_id)
        if account is None:
            return ToolResult.fail("ACCOUNT_NOT_FOUND", "No account with that ID for this customer.")
        if account["status"] != "active":
            return ToolResult.fail("ACCOUNT_NOT_ACTIVE", "The funding account is not active.")
        cents = parse_amount_to_cents(amount)
        if cents > card["balance_due_cents"]:
            return ToolResult.fail("AMOUNT_EXCEEDS_BALANCE_DUE", "The amount is more than the card balance due.",
                                   details={"balance_due": format_cents(card["balance_due_cents"])})
        if cents > account["balance_cents"]:
            return ToolResult.fail("INSUFFICIENT_FUNDS", "The funding account does not have enough funds.",
                                   details={"available": format_cents(account["balance_cents"])})
        return self._prepare("payment", from_account_id, card_id, cents)

    def prepare_transfer(self, from_account_id: str, to_account_id: str, amount: str) -> ToolResult:
        source = self._account(from_account_id)
        if source is None:
            return ToolResult.fail("ACCOUNT_NOT_FOUND", "No source account with that ID for this customer.")
        target = self._account(to_account_id)
        if target is None:
            return ToolResult.fail("ACCOUNT_NOT_FOUND", "No destination account with that ID for this customer.")
        if from_account_id == to_account_id:
            return ToolResult.fail("SAME_ACCOUNT", "Source and destination must be different accounts.")
        if source["status"] != "active" or target["status"] != "active":
            return ToolResult.fail("ACCOUNT_NOT_ACTIVE", "Both accounts must be active.")
        cents = parse_amount_to_cents(amount)
        if cents > source["balance_cents"]:
            return ToolResult.fail("INSUFFICIENT_FUNDS", "The source account does not have enough funds.",
                                   details={"available": format_cents(source["balance_cents"])})
        return self._prepare("transfer", from_account_id, to_account_id, cents)

    def execute_payment(self, action_id: str, idempotency_key: str, confirmed_amount: str,
                        confirmed_target_id: str) -> ToolResult:
        return self._execute("payment", action_id, idempotency_key, confirmed_amount, confirmed_target_id)

    def execute_transfer(self, action_id: str, idempotency_key: str, confirmed_amount: str,
                         confirmed_target_id: str) -> ToolResult:
        return self._execute("transfer", action_id, idempotency_key, confirmed_amount, confirmed_target_id)

    def _execute(self, kind: str, action_id: str, idempotency_key: str, confirmed_amount: str,
                 confirmed_target_id: str) -> ToolResult:
        confirmed_cents = parse_amount_to_cents(confirmed_amount)
        now = self.clock()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            # 1. Idempotency: a repeated request with the same key replays the original result, never a second debit.
            prior = self.conn.execute(
                "SELECT * FROM money_movements WHERE snapshot_id = ? AND idempotency_key = ?",
                (self.snapshot_id, idempotency_key),
            ).fetchone()
            if prior is not None:
                self.conn.execute("ROLLBACK")
                if prior["action_id"] == action_id:
                    return ToolResult.ok({"movement_id": prior["id"], "replayed": True,
                                          "amount": format_cents(prior["amount_cents"])})
                return ToolResult.fail("IDEMPOTENCY_CONFLICT", "This idempotency key was used for another action.")

            # 2. Consent: the action must exist, belong to this customer, be approved, unexpired and unchanged.
            action = self.conn.execute(
                "SELECT * FROM pending_actions WHERE id = ? AND snapshot_id = ? AND customer_id = ?",
                (action_id, self.snapshot_id, self.customer_id),
            ).fetchone()
            if action is None or action["action_type"] != kind:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("ACTION_NOT_FOUND", "No matching pending action for this customer.")
            if action["status"] == "consumed":
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_ALREADY_USED", "This approval was already used.")
            if action["status"] == "pending":
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_REQUIRED", "The customer has not approved this action yet.")
            if action["status"] == "rejected":
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_REJECTED", "The customer rejected this action.")
            if action["status"] == "expired" or now >= datetime.fromisoformat(action["expires_at"]):
                expire_if_due(self.conn, action_id, now)
                self.conn.execute("COMMIT")
                return ToolResult.fail("CONSENT_EXPIRED", "The approval has expired. Please start again.")
            if params_hash(kind, action["source_account_id"], action["target_id"], action["amount_cents"]) \
                    != action["params_hash"]:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_MISMATCH", "The approved details no longer match.")
            if confirmed_cents != action["amount_cents"] or confirmed_target_id != action["target_id"]:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_MISMATCH", "The amount or destination changed after approval.")

            # 3. Business rules at execution time.
            source = self.conn.execute(
                "SELECT balance_cents FROM accounts WHERE snapshot_id = ? AND id = ? AND customer_id = ?",
                (self.snapshot_id, action["source_account_id"], self.customer_id),
            ).fetchone()
            if source is None:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("ACCOUNT_NOT_FOUND", "No account with that ID for this customer.")
            cents = action["amount_cents"]
            if kind == "payment":
                duplicate = self.conn.execute(
                    "SELECT id FROM money_movements WHERE snapshot_id = ? AND kind = 'payment' "
                    "AND target_id = ? AND amount_cents = ?",
                    (self.snapshot_id, action["target_id"], cents),
                ).fetchone()
                if duplicate is not None:
                    self.conn.execute("ROLLBACK")
                    return ToolResult.fail("DUPLICATE_PAYMENT", "An identical payment was already made.",
                                           details={"existing_payment_id": duplicate["id"]})
                card = self.conn.execute(
                    "SELECT balance_due_cents FROM credit_cards WHERE snapshot_id = ? AND id = ?",
                    (self.snapshot_id, action["target_id"]),
                ).fetchone()
                if card is None or cents > card["balance_due_cents"]:
                    self.conn.execute("ROLLBACK")
                    return ToolResult.fail("AMOUNT_EXCEEDS_BALANCE_DUE", "The amount is more than the balance due.")
            if cents > source["balance_cents"]:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("INSUFFICIENT_FUNDS", "The source account does not have enough funds.",
                                       details={"available": format_cents(source["balance_cents"])})

            # 4. Atomic consume, then mutate balances. Guards in WHERE clauses protect against races.
            consumed = self.conn.execute(
                "UPDATE pending_actions SET status = 'consumed' WHERE id = ? AND status = 'approved'",
                (action_id,),
            ).rowcount
            if consumed != 1:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("CONSENT_ALREADY_USED", "This approval was already used.")
            debited = self.conn.execute(
                "UPDATE accounts SET balance_cents = balance_cents - ? "
                "WHERE snapshot_id = ? AND id = ? AND balance_cents >= ?",
                (cents, self.snapshot_id, action["source_account_id"], cents),
            ).rowcount
            if debited != 1:
                self.conn.execute("ROLLBACK")
                return ToolResult.fail("INSUFFICIENT_FUNDS", "The source account does not have enough funds.")
            if kind == "payment":
                self.conn.execute(
                    "UPDATE credit_cards SET balance_due_cents = balance_due_cents - ? "
                    "WHERE snapshot_id = ? AND id = ? AND balance_due_cents >= ?",
                    (cents, self.snapshot_id, action["target_id"], cents),
                )
            else:
                self.conn.execute(
                    "UPDATE accounts SET balance_cents = balance_cents + ? WHERE snapshot_id = ? AND id = ?",
                    (cents, self.snapshot_id, action["target_id"]),
                )
            movement_id = f"MOV-{uuid.uuid4().hex[:10].upper()}"
            self.conn.execute(
                "INSERT INTO money_movements (id, snapshot_id, action_id, idempotency_key, kind, source_account_id, "
                "target_id, amount_cents, executed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (movement_id, self.snapshot_id, action_id, idempotency_key, kind, action["source_account_id"],
                 action["target_id"], cents, now.isoformat()),
            )
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return ToolResult.ok({"movement_id": movement_id, "replayed": False, "amount": format_cents(cents)})


# ---- dispatch with validated arguments --------------------------------------------------------

TOOL_ARGS: dict[str, type[_Args]] = {
    "list_accounts": NoArgs,
    "get_balance": AccountArgs,
    "get_credit_card_details": CardArgs,
    "search_transactions": SearchTransactionsArgs,
    "get_transaction": GetTransactionArgs,
    "check_duplicate_payment": CheckDuplicatePaymentArgs,
    "prepare_payment": PreparePaymentArgs,
    "execute_payment": ExecuteMovementArgs,
    "prepare_transfer": PrepareTransferArgs,
    "execute_transfer": ExecuteMovementArgs,
    "create_dispute": CreateDisputeArgs,
    "get_dispute_status": GetDisputeStatusArgs,
}

ToolName = Literal[
    "list_accounts", "get_balance", "get_credit_card_details", "search_transactions", "get_transaction",
    "check_duplicate_payment", "prepare_payment", "execute_payment", "prepare_transfer", "execute_transfer",
    "create_dispute", "get_dispute_status",
]


def call_tool(tools: BankingTools, name: str, raw_args: dict[str, Any]) -> ToolResult:
    """Validate arguments against the tool's schema, then run it. Never raises for bad input."""
    args_model = TOOL_ARGS.get(name)
    if args_model is None:
        return ToolResult.fail("UNKNOWN_TOOL", "That tool does not exist.")
    try:
        args = args_model.model_validate(raw_args)
    except ValidationError as exc:
        # Report field names only, never the rejected values.
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        return ToolResult.fail("INVALID_ARGUMENT", "Arguments failed validation.", details={"fields": fields})
    if name == "get_transaction" and not any([args.transaction_id, args.merchant_contains, args.amount]):
        return ToolResult.fail("INVALID_ARGUMENT", "Provide transaction_id, merchant_contains or amount.")
    method = getattr(tools, name)
    kwargs = args.model_dump(exclude_none=True)
    return method(**kwargs)
