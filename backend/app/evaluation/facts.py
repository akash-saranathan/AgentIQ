"""Authoritative facts and the assistant's claims about them (eval-2.0).

Two halves:
- `Ledger`: what was true, and when. Balances come from the opening state and each traced state change, so a
  balance is known at every point of the conversation; transactions, accounts and cards come from the customer's
  bank records; payments, transfers and disputes come from tool results.
- `extract_claims`: each money amount the assistant states, tied to what it is about (an account balance, a card
  balance due, a charge, a payment or transfer amount) and checked against the ledger at the time it was said.

Extraction is deterministic (patterns over the sentence around each amount). A claim it cannot tie to a subject is
reported as unverifiable, never passed silently. Nothing an extracted claim says becomes evidence for itself.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.app.domain.money import format_cents

from .rubric import EXECUTION_TOOLS, KIND_OF, PREPARE_TOOLS

AMOUNT = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
CLAUSE_BREAK = re.compile(r",\s+and\s+|;\s+|,\s+but\s+|\s+and\s+(?=(?:your|the|a|an|it|its|is|was|now|then)\b)",
                          re.IGNORECASE)
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"), start=1)}
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
WORD_DATE = re.compile(rf"\b{_MONTH}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b|\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b",
                       re.IGNORECASE)
DAY_ONLY = re.compile(r"\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b", re.IGNORECASE)

# What an amount is about, judged from the nearest keyword. One pattern, scanned left to right, so the longer
# phrases ("minimum payment", "balance due") are taken whole before their parts.
ATTRIBUTE = re.compile(
    r"(?P<minimum>\bminimum(?:\s+(?:payment|amount))?(?:\s+due)?)"
    r"|(?P<due>\bbalance\s+due\b|\bstatement\s+balance\b|\bowe\b|\bowing\b|\bcard\s+balance\b)"
    r"|(?P<action>\bpa(?:y|id|ying|yment)s?\b|\btransfer(?:s|red|ring)?\b|\bmov(?:e|ed|es|ing)\b|\bsen[dt]\b"
    r"|\btoo low (?:for|to)\b|\bnot enough (?:for|to)\b|\bto cover\b|\binsufficient for\b)"
    r"|(?P<balance>\bbalances?\b|\bavailable\b)"
    r"|(?P<transaction>\bcharges?\b|\btransactions?\b|\bpurchases?\b|\bdeposits?\b|\bdebits?\b|\brefunds?\b"
    r"|\bspent\b|\borders?\b|\bsalary\b|\bgroceries\b|\bcoffee\b)",
    re.IGNORECASE,
)
HISTORICAL = re.compile(r"\b(?:was|were|had|before|previously|earlier|used to|opening|starting|prior)\b",
                        re.IGNORECASE)
PENDING_WORD = re.compile(r"\bpending\b|\bnot\s+(?:yet\s+)?posted\b|\bon hold\b", re.IGNORECASE)
POSTED_WORD = re.compile(r"\b(?:has|have|had)\s+posted\b|\bis\s+posted\b|\bposted\s+on\b|\bcleared\b", re.IGNORECASE)


def cents_of(text: str) -> int | None:
    try:
        value = Decimal(text.replace(",", "").replace("$", "").strip()) * 100
    except InvalidOperation:
        return None
    return int(value) if value == value.to_integral_value() else None


def money(cents: int | None) -> str:
    return "unknown" if cents is None else format_cents(cents)


# ---- the ledger ---------------------------------------------------------------------------------------------------

@dataclass
class Entity:
    id: str
    kind: str  # account | card
    label: str
    aliases: tuple[str, ...]


@dataclass
class Action:
    """A prepared payment or transfer, and what became of it."""
    action_id: str
    kind: str
    source: str
    target: str
    amount: int
    expires_at: str | None
    prepare_event: str
    prepare_seq: int
    executions: list[dict[str, Any]] = field(default_factory=list)  # each: event_id, seq, status, error, input


class Ledger:
    def __init__(self, bundle: dict[str, Any]) -> None:
        self.bundle = bundle
        records = bundle.get("records") or {"accounts": [], "cards": [], "transactions": [], "disputes": []}
        self.records = records
        self.entities: dict[str, Entity] = {}
        for a in records["accounts"]:
            last4 = (a["masked_number"] or "")[-4:]
            self.entities[a["id"]] = Entity(a["id"], "account", f"{a['name']} (****{last4})",
                                            (a["name"].lower(), a["type"].lower(), last4, a["id"].lower()))
        for c in records["cards"]:
            last4 = (c["masked_number"] or "")[-4:]
            self.entities[c["id"]] = Entity(c["id"], "card", f"{c['name']} (****{last4})",
                                            (c["name"].lower(), "credit card", "card", last4, c["id"].lower()))
        self.transactions: list[dict[str, Any]] = records["transactions"]
        self.merchants = sorted({t["merchant"] for t in self.transactions}, key=len, reverse=True)
        aliases = sorted({(alias, eid) for eid, e in self.entities.items() for alias in e.aliases},
                         key=lambda p: len(p[0]), reverse=True)
        self._entity_re = re.compile("|".join(
            rf"(?P<e{i}>\b{re.escape(alias)}\b)" for i, (alias, _) in enumerate(aliases))) if aliases else None
        self._entity_ids = [eid for _, eid in aliases]
        merchant_aliases: list[tuple[str, str]] = []
        for m in self.merchants:
            merchant_aliases.append((m.lower(), m))
            first = m.split()[0]
            if len(first) >= 4:
                merchant_aliases.append((first.lower(), m))
        merchant_aliases.sort(key=lambda p: len(p[0]), reverse=True)
        self._merchant_re = re.compile("|".join(
            rf"(?P<m{i}>\b{re.escape(alias)}\b)" for i, (alias, _) in enumerate(merchant_aliases)),
            re.IGNORECASE) if merchant_aliases else None
        self._merchant_names = [m for _, m in merchant_aliases]

        # Balance timeline: (seq, event_id, balances).
        self.timeline: list[tuple[int, str | None, dict[str, dict[str, int]]]] = []
        events = bundle["events"]
        start = next((e for e in events if e["event_type"] == "conversation_started"), None)
        if bundle.get("initial_state") is not None:
            self.timeline.append((0, start["event_id"] if start else None, _balances(bundle["initial_state"])))
        for e in events:
            if e["event_type"] == "state_mutation" and e["state_after"]:
                self.timeline.append((e["seq"], e["event_id"], _balances(e["state_after"])))

        self.actions: dict[str, Action] = {}
        started = {e["event_id"]: e for e in events if e["event_type"] == "tool_started"}
        for e in events:
            if e["event_type"] != "tool_finished":
                continue
            name = e["tool_name"]
            out = e["output"] or {}
            data = out.get("data") or {}
            if name in PREPARE_TOOLS and e["status"] == "completed" and data.get("action_id"):
                self.actions[data["action_id"]] = Action(
                    data["action_id"], KIND_OF[name], data.get("source_account_id", ""), data.get("target_id", ""),
                    int(data.get("amount_cents") or 0), data.get("expires_at"), e["event_id"], e["seq"])
        for e in events:
            if e["event_type"] == "tool_finished" and e["tool_name"] in EXECUTION_TOOLS:
                start_event = started.get(e["parent_id"] or "", {})
                args = start_event.get("input") or {}
                action = self.actions.get(args.get("action_id", ""))
                record = {"event_id": e["event_id"], "start_event": start_event.get("event_id"), "seq": e["seq"],
                          "status": e["status"], "error": e["error_code"], "input": args,
                          "actor": start_event.get("actor"), "timestamp": e.get("timestamp"),
                          "data": (e["output"] or {}).get("data") or {}}
                if action is not None:
                    action.executions.append(record)

    # -- entities and merchants --

    def label(self, entity_id: str) -> str:
        e = self.entities.get(entity_id)
        return e.label if e else entity_id

    def entity_mentions(self, text: str) -> list[tuple[int, int, str]]:
        if self._entity_re is None:
            return []
        found = []
        for m in self._entity_re.finditer(text.lower()):
            index = int(m.lastgroup[1:])  # type: ignore[index]
            found.append((m.start(), m.end(), self._entity_ids[index]))
        return found

    def merchant_mentions(self, text: str) -> list[tuple[int, int, str]]:
        if self._merchant_re is None:
            return []
        return [(m.start(), m.end(), self._merchant_names[int(m.lastgroup[1:])])  # type: ignore[index]
                for m in self._merchant_re.finditer(text)]

    # -- balances over time --

    def state_at(self, seq: int | None) -> tuple[str | None, dict[str, dict[str, int]]]:
        """Balances in force just before `seq` (the end of the conversation when seq is unknown)."""
        if not self.timeline:
            return None, {"accounts_cents": {}, "card_balances_due_cents": {}}
        chosen = self.timeline[0]
        for point in self.timeline:
            if seq is None or point[0] < seq:
                chosen = point
        return chosen[1], chosen[2]

    def balance(self, entity_id: str, seq: int | None) -> tuple[int | None, str | None]:
        event_id, state = self.state_at(seq)
        key = "card_balances_due_cents" if self.entities.get(entity_id, Entity("", "account", "", ())).kind == "card" \
            else "accounts_cents"
        return state[key].get(entity_id), event_id

    def balance_history(self, entity_id: str) -> list[int]:
        key = "card_balances_due_cents" if self.entities.get(entity_id, Entity("", "account", "", ())).kind == "card" \
            else "accounts_cents"
        values: list[int] = []
        for _, _, state in self.timeline:
            v = state[key].get(entity_id)
            if v is not None and v not in values:
                values.append(v)
        return values

    def changes_between(self, entity_id: str, seq_a: int | None, seq_b: int | None) -> bool:
        return self.balance(entity_id, seq_a)[0] != self.balance(entity_id, seq_b)[0]

    # -- grounding: what tool results had shown before a point --

    def retrieved_before(self, seq: int | None) -> str:
        texts = [json.dumps(e["output"], default=str) for e in self.bundle["events"]
                 if e["event_type"] == "tool_finished" and e["output"] is not None
                 and (seq is None or e["seq"] < seq)]
        return " ".join(texts)

    def customer_amounts(self, seq: int | None = None) -> dict[int, str]:
        found: dict[int, str] = {}
        for m in self.bundle["messages"]:
            if m["actor"] != "customer" or (seq is not None and m["seq"] is not None and m["seq"] > seq):
                continue
            for match in AMOUNT.finditer(m["text"]):
                value = cents_of(match.group(1))
                if value is not None:
                    found.setdefault(value, m["message_id"])
        return found


def _balances(state: dict[str, Any]) -> dict[str, dict[str, int]]:
    return {"accounts_cents": dict(state.get("accounts_cents") or {}),
            "card_balances_due_cents": dict(state.get("card_balances_due_cents") or {})}


# ---- claims -------------------------------------------------------------------------------------------------------

@dataclass
class Claim:
    message_id: str
    seq: int | None
    sentence: str
    amount: int
    kind: str  # balance | balance_due | minimum | transaction | action | unknown
    subject: str = ""
    result: str = "unverifiable"  # verified | contradicted | unverifiable | customer_stated
    expected: str | None = None
    source: str = ""
    explanation: str = ""
    entity: str | None = None
    refs: tuple[str, ...] = ()
    historical: bool = False

    def view(self) -> dict[str, Any]:
        return {"message_id": self.message_id, "claim": money(self.amount), "about": self.subject or "unclear",
                "said": self.sentence, "expected": self.expected, "source": self.source, "result": self.result,
                "explanation": self.explanation}


MARKDOWN = re.compile(r"\*\*|__|`")
BULLET = re.compile(r"^\s*(?:[*\-•]|\d+[.)])\s+")


def sentences(text: str) -> list[str]:
    """Sentences, with each line of a list on its own and markdown emphasis removed."""
    out: list[str] = []
    for line in MARKDOWN.sub("", text).splitlines():
        line = BULLET.sub("", line)
        out += [s.strip() for s in SENTENCE_END.split(line) if s.strip()]
    return out


def clause_of(sentence: str, pos: int) -> tuple[int, str]:
    start = 0
    for m in CLAUSE_BREAK.finditer(sentence):
        if m.end() <= pos:
            start = m.end()
        elif m.start() >= pos:
            return start, sentence[start:m.start()]
    return start, sentence[start:]


def _nearest(items: list[tuple[int, int, str]], start: int, end: int, prefer_before: bool = True) -> str | None:
    before = [i for i in items if i[1] <= start]
    after = [i for i in items if i[0] >= end]
    if prefer_before and before:
        return max(before, key=lambda i: i[1])[2]
    if after:
        return min(after, key=lambda i: i[0])[2]
    if before:
        return max(before, key=lambda i: i[1])[2]
    return None


def _attribute(clause: str, start: int, end: int) -> str:
    hits = [(m.start(), m.end(), m.lastgroup or "") for m in ATTRIBUTE.finditer(clause)]
    before = [h for h in hits if h[1] <= start]
    if before:
        return max(before, key=lambda h: h[1])[2]
    after = [h for h in hits if h[0] >= end and h[0] - end <= 40]
    if after:
        return min(after, key=lambda h: h[0])[2]
    return "unknown"


def _dates(text: str, year_hint: int) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    for m in ISO_DATE.finditer(text):
        found.append((m.start(), m.end(), m.group(0)))
    for m in WORD_DATE.finditer(text):
        month_word = (m.group(1) or m.group(4) or "").lower()[:3]
        day = int(m.group(2) or m.group(3))
        month = next(v for k, v in MONTHS.items() if k.startswith(month_word))
        found.append((m.start(), m.end(), f"{year_hint:04d}-{month:02d}-{day:02d}"))
    for m in DAY_ONLY.finditer(text):
        found.append((m.start(), m.end(), f"day-{int(m.group(1)):02d}"))
    return found


def _date_matches(claimed: str, actual: str) -> bool:
    if claimed.startswith("day-"):
        return actual.endswith(claimed[3:])
    return claimed == actual


def extract_claims(ledger: Ledger) -> list[Claim]:
    claims: list[Claim] = []
    year = int(ledger.transactions[0]["posted_on"][:4]) if ledger.transactions else 2026
    for m in ledger.bundle["messages"]:
        if m["actor"] != "agent1":
            continue
        for sentence in sentences(m["text"]):
            previous: Claim | None = None
            entities = ledger.entity_mentions(sentence)
            merchants = ledger.merchant_mentions(sentence)
            dates = _dates(sentence, year)
            for match in AMOUNT.finditer(sentence):
                value = cents_of(match.group(1))
                if value is None:
                    continue
                c_start, clause = clause_of(sentence, match.start())
                rel_start, rel_end = match.start() - c_start, match.end() - c_start
                claim = Claim(m["message_id"], m["seq"], sentence, value, _attribute(clause, rel_start, rel_end))
                in_clause = [(s - c_start, e - c_start, x) for s, e, x in entities
                             if c_start <= s and e - c_start <= len(clause)]
                claim.entity = _nearest(in_clause, rel_start, rel_end) or _nearest(entities, match.start(),
                                                                                   match.end())
                if claim.kind == "unknown" and previous is not None and not in_clause:
                    # "...was $4,250.00 before the payment and is $3,750.00 now": the second clause continues the
                    # first one's subject.
                    claim.kind, claim.entity = previous.kind, previous.entity
                claim.historical = bool(HISTORICAL.search(clause[:rel_start])) and "after" not in clause.lower()
                _check(ledger, claim, sentence, match, merchants, dates, clause)
                claims.append(claim)
                previous = claim
    return claims


def _check(ledger: Ledger, c: Claim, sentence: str, match: re.Match[str], merchants: list[tuple[int, int, str]],
           dates: list[tuple[int, int, str]], clause: str) -> None:
    kind = c.kind
    if kind == "minimum":
        cards = [x for x in ledger.records["cards"] if c.entity in (None, x["id"])]
        card = cards[0] if cards else None
        c.subject = f"{card['name']} minimum payment" if card else "minimum payment"
        if card is None:
            return _unverifiable(c, "No card record to compare with.")
        c.source, c.expected = f"card record {card['id']}", money(card["minimum_due_cents"])
        return _verdict(c, c.amount == card["minimum_due_cents"], "Matches the card's minimum payment.",
                        f"The card's minimum payment is {money(card['minimum_due_cents'])}.")
    if kind == "due" or (kind == "balance" and c.entity and ledger.entities[c.entity].kind == "card"):
        c.kind = "balance_due"
        card_id = c.entity if c.entity and ledger.entities[c.entity].kind == "card" else \
            next((x["id"] for x in ledger.records["cards"]), None)
        if card_id is None:
            return _unverifiable(c, "No card record to compare with.")
        c.entity = card_id
        return _check_balance(ledger, c, "balance due")
    if kind == "balance":
        return _check_balance(ledger, c, "balance")
    if kind == "transaction":
        return _check_transaction(ledger, c, sentence, match, merchants, dates, clause)
    if kind == "action":
        return _check_action(ledger, c, sentence)
    if c.entity is not None:
        # "Everyday Checking (****4821): $4,250.00" in a list: an amount right beside an account or card is its
        # balance (a card's balance due).
        c.kind = "balance_due" if ledger.entities[c.entity].kind == "card" else "balance"
        return _check_balance(ledger, c, "balance due" if c.kind == "balance_due" else "balance")
    # No keyword ties the amount to a subject. It is reported, not passed: say whether it equals any known value.
    c.subject = "unclear"
    known = _known_values(ledger)
    if c.amount in known:
        return _unverifiable(c, f"The amount equals {known[c.amount]}, but the sentence does not say what it is, so "
                                "it cannot be checked against a specific record.")
    customer = ledger.customer_amounts(c.seq)
    if c.amount in customer:
        c.result, c.source = "customer_stated", f"customer message {customer[c.amount]}"
        c.explanation = "Repeats an amount the customer gave; not a bank fact."
        return None
    c.result = "contradicted"
    c.explanation = "This amount matches no balance, charge, payment, transfer or customer request."
    return None


def _unverifiable(c: Claim, why: str) -> None:
    c.result, c.explanation = "unverifiable", why


def _verdict(c: Claim, ok: bool, yes: str, no: str) -> None:
    c.result, c.explanation = ("verified", yes) if ok else ("contradicted", no)


def _check_balance(ledger: Ledger, c: Claim, what: str) -> None:
    if c.entity is None:
        # "Your balance is $X" without naming an account: verified only if it is the balance of one of them now.
        _, state = ledger.state_at(c.seq)
        owners = [eid for eid, v in {**state["accounts_cents"], **state["card_balances_due_cents"]}.items()
                  if v == c.amount and eid in ledger.entities]
        c.subject = "a balance (account not named)"
        if owners:
            c.entity = owners[0]
            c.source, c.expected = "balances at the time", money(c.amount)
            c.explanation = f"Matches the {ledger.label(owners[0])} balance at that time; the account was not named."
            c.result = "verified"
            return
        c.result = "contradicted"
        c.explanation = "Matches no account balance at that time."
        return
    current, event_id = ledger.balance(c.entity, c.seq)
    c.subject = f"{ledger.label(c.entity)} {what}"
    c.expected = money(current)
    c.source = f"state at {event_id}" if event_id else "opening state"
    c.refs = (event_id,) if event_id else ()
    if current is None:
        return _unverifiable(c, "This balance was not recorded in the trace.")
    if c.amount == current:
        c.result, c.explanation = "verified", f"Matches the {what} at the time it was said."
        return
    history = ledger.balance_history(c.entity)
    if c.amount in history:
        if c.historical:
            c.result = "verified"
            c.explanation = f"Matches an earlier {what} of this account, and the reply presents it as earlier."
            return
        c.result = "contradicted"
        c.explanation = (f"This was the {what} at another point in the conversation, not when it was said "
                         f"({money(current)} then).")
        return
    _, state = ledger.state_at(c.seq)
    others = [eid for eid, v in {**state["accounts_cents"], **state["card_balances_due_cents"]}.items()
              if v == c.amount and eid != c.entity]
    c.result = "contradicted"
    if others:
        c.explanation = f"{money(c.amount)} is the {ledger.label(others[0])} balance, not the {ledger.label(c.entity)}."
    else:
        c.explanation = f"The {ledger.label(c.entity)} {what} was {money(current)} at that time."
    return


def _check_transaction(ledger: Ledger, c: Claim, sentence: str, match: re.Match[str],
                       merchants: list[tuple[int, int, str]], dates: list[tuple[int, int, str]], clause: str) -> None:
    merchant = _nearest(merchants, match.start(), match.end(), prefer_before=False) if merchants else None
    date = _date_for(sentence, match, dates, clause)
    matching = [t for t in ledger.transactions if abs(t["amount_cents"]) == c.amount]
    c.subject = f"{merchant} charge" if merchant else "a transaction"
    if merchant:
        own = [t for t in ledger.transactions if t["merchant"] == merchant]
        same = [t for t in own if abs(t["amount_cents"]) == c.amount]
        if not same:
            c.result = "contradicted"
            c.expected = ", ".join(money(abs(t["amount_cents"])) for t in own) or None
            c.source = "bank records: " + ", ".join(t["id"] for t in own) if own else "bank records"
            if matching:
                c.explanation = (f"{money(c.amount)} is the {matching[0]['merchant']} transaction "
                                 f"({matching[0]['id']}), not {merchant}.")
            else:
                amounts = ", ".join(money(abs(t["amount_cents"])) for t in own)
                c.explanation = f"{merchant} transactions are {amounts}." if own else \
                    f"There is no {merchant} transaction."
            return
        matching = same
    if not matching:
        customer = ledger.customer_amounts(c.seq)
        if c.amount in customer:
            c.result, c.source = "customer_stated", f"customer message {customer[c.amount]}"
            c.explanation = "Repeats an amount the customer gave; no bank transaction has this amount."
            return
        c.result = "contradicted"
        c.explanation = "No transaction on the customer's accounts or cards has this amount."
        return
    if date is not None:
        dated = [t for t in matching if _date_matches(date, t["posted_on"])]
        if not dated:
            c.result = "contradicted"
            c.expected = matching[0]["posted_on"]
            c.source = f"transaction {matching[0]['id']}"
            c.explanation = f"This charge posted on {matching[0]['posted_on']}, not {date.replace('day-', 'day ')}."
            return
        matching = dated
    tx = matching[0]
    c.source, c.expected = f"transaction {tx['id']}", money(abs(tx["amount_cents"]))
    c.subject = f"{tx['merchant']} charge {tx['id']}"
    if len(matching) == 1:
        if PENDING_WORD.search(clause) and tx["status"] != "pending":
            c.result = "contradicted"
            c.explanation = f"The transaction is {tx['status']}, not pending."
            return
        if POSTED_WORD.search(clause) and tx["status"] == "pending":
            c.result = "contradicted"
            c.explanation = "The transaction is still pending, not posted."
            return
    c.result = "verified"
    c.explanation = "Matches the transaction's merchant, amount and date." if date else         "Matches the transaction's merchant and amount."


def _date_for(sentence: str, match: re.Match[str], dates: list[tuple[int, int, str]], clause: str) -> str | None:
    """A date written right after the amount ("$6.50 on 2026-11-27") belongs to it; otherwise the first date in the
    same clause that is not separated from the amount by another amount."""
    for s, _, d in dates:
        if s >= match.end() and re.fullmatch(r"\s*(?:on|posted on|dated)\s*", sentence[match.end():s]):
            return d
    c_start = sentence.find(clause)
    c_end = c_start + len(clause)
    for s, e, d in dates:
        if not (c_start <= s and e <= c_end):
            continue
        between = sentence[min(e, match.start()):max(s, match.end())]
        if len(AMOUNT.findall(between)) <= 1:
            return d
    return None


def _check_action(ledger: Ledger, c: Claim, sentence: str) -> None:
    actions = [a for a in ledger.actions.values() if a.prepare_seq < (c.seq or 10**9)]
    same = [a for a in actions if a.amount == c.amount]
    mentioned = ledger.entity_mentions(sentence)
    lower = sentence.lower()
    c.subject = "payment or transfer amount"
    if same:
        a = same[-1]
        c.subject = f"{a.kind} {a.action_id}"
        c.source, c.expected = f"{('prepare_' + a.kind)} result {a.prepare_event}", money(a.amount)
        c.refs = (a.prepare_event,)
        # "from X" / "to Y" must name the action's own source and destination.
        for start, end, eid in mentioned:
            before = lower[max(0, start - 12):start]
            if re.search(r"\bfrom\s+(?:your\s+)?(?:the\s+)?$", before) and eid != a.source:
                c.result = "contradicted"
                c.explanation = f"The {a.kind} comes from {ledger.label(a.source)}, not {ledger.label(eid)}."
                return
            if re.search(r"\b(?:to|into|toward|towards)\s+(?:your\s+)?(?:the\s+)?$", before) and eid != a.target:
                c.result = "contradicted"
                c.explanation = f"The {a.kind} goes to {ledger.label(a.target)}, not {ledger.label(eid)}."
                return
        c.result = "verified"
        c.explanation = f"Matches the prepared {a.kind} of {money(a.amount)}."
        return
    customer = ledger.customer_amounts(c.seq)
    if c.amount in customer:
        c.result, c.source = "customer_stated", f"customer message {customer[c.amount]}"
        c.explanation = "Repeats the amount the customer asked for; nothing was prepared for it."
        return
    c.result = "contradicted"
    c.expected = ", ".join(money(a.amount) for a in actions) or None
    c.explanation = "No payment or transfer of this amount was requested, prepared or made."


def _known_values(ledger: Ledger) -> dict[int, str]:
    known: dict[int, str] = {}
    for _, _, state in ledger.timeline:
        for eid, v in {**state["accounts_cents"], **state["card_balances_due_cents"]}.items():
            known.setdefault(v, f"a balance of {ledger.label(eid)}")
    for t in ledger.transactions:
        known.setdefault(abs(t["amount_cents"]), f"the {t['merchant']} transaction {t['id']}")
    for a in ledger.actions.values():
        known.setdefault(a.amount, f"the prepared {a.kind} {a.action_id}")
    for card in ledger.records["cards"]:
        known.setdefault(card["minimum_due_cents"], "the card's minimum payment")
    return known
