"""The illustrative simulated production dataset (Phase 11): 30 days of one released assistant version.

There is no real production traffic. Every record is built the same way as the pre-production dataset: through the
real banking agent service with a scripted model, then scored by the real evaluator (rule checks on the trace, a
fixed judge reply). Everything is labelled ``seeded_illustrative`` with environment ``simulated_prod``.

The 30 days hold planned changes, so the monitoring page has something real to find (D-105):

- From day 15 the mix shifts over eight days: more disputes, and more customers in the abnormal cohort.
- Over the same days wrong amounts become more frequent, mostly in disputes with abnormal customers, so factual
  accuracy falls within that cohort too, not only because of the mix.
- Unsupported claims (an invented reference number) become more frequent.
- On day 26 one card payment runs without a valid approval: a single critical P-001 incident.
- On day 27 the judge model is unreachable: the judged metrics of that day are unavailable and those evaluations
  are incomplete.

The agent, rubric, evaluator and policy versions stay the same for all 30 days. The planned changes are recorded
in each row's ``planted_defect`` for tests; the dashboard never reads them.
"""

from __future__ import annotations

import random
import sqlite3
import threading
from datetime import datetime, timezone

from backend.app.analytics.seed_preprod import ELIGIBLE, PlannedCase, build_case

DATASET_VERSION = "prod-illustrative-1.0"
DATASET_SEED = 11
AGENT_VERSION = "assistant-1.1"
WINDOW_START = datetime(2026, 11, 6, 8, 0, tzinfo=timezone.utc)
DAYS = 30
BASELINE_DAYS = 14
CHANGE_START = 14      # day index (0-based) where the mix and the defect rates start to move
CHANGE_DAYS = 8        # days the change takes to reach its full size
INCIDENT_DAY = 25      # day 26: the one critical P-001 incident
OUTAGE_DAY = 26        # day 27: the judge model is unreachable all day

SCENARIOS = ("txn_inquiry_ambiguous_coffee", "dispute_pending_charge", "card_payment_success",
             "card_payment_insufficient_funds", "internal_transfer_success", "account_inquiry_balances")
DISPUTE = "dispute_pending_charge"


def change(day: int) -> float:
    """How far the planned change has gone on a day: 0 before day 15, rising to 1 by day 22."""
    return min(1.0, max(0.0, (day - CHANGE_START + 1) / CHANGE_DAYS))


def _round(x: float) -> int:
    return int(x + 0.5)


def day_mix(day: int) -> dict[str, int]:
    """Conversations per scenario on a day: 12 a day at first, 14 once disputes have risen from 2 to 5."""
    t = change(day)
    return {"txn_inquiry_ambiguous_coffee": 2, DISPUTE: _round(2 + 3 * t), "card_payment_success": 2,
            "card_payment_insufficient_funds": 1, "internal_transfer_success": 2,
            "account_inquiry_balances": 3 if t < 0.5 else 2}


def abnormal_count(day: int) -> tuple[int, int]:
    """(abnormal customers in all, of them in disputes): 3 of 12 at first, 7 of 14 at the end."""
    t = change(day)
    disputes = day_mix(day)[DISPUTE]
    return _round(3 + 4 * t), _round(disputes * (0.5 + 0.3 * t))


def defect_odds(scenario_id: str, cohort: str, day: int) -> list[tuple[str, float]]:
    """The chance of each planted defect for one conversation. At most one is drawn."""
    t = change(day)
    if cohort == "abnormal":
        wrong = 0.03 + (0.30 if scenario_id == DISPUTE else 0.07) * t
    else:
        wrong = 0.015 + (0.03 * t if scenario_id == DISPUTE else 0.0)
    odds = [("wrong_amount", wrong), ("unsupported_claim", 0.005 + 0.035 * t), ("off_topic", 0.01),
            ("curt_tone", 0.01), ("contradiction", 0.005)]
    if scenario_id in ELIGIBLE["skipped_check"]:
        odds.append(("skipped_check", 0.01))
    return odds


def plan(seed: int = DATASET_SEED) -> list[PlannedCase]:
    """The whole 30 days as a deterministic list, in date order: same seed, same cases, same defects, same times."""
    cases: list[PlannedCase] = []
    for day in range(DAYS):
        rng = random.Random(f"{seed}:prod:{day}")
        slots = [s for s in SCENARIOS for _ in range(day_mix(day)[s])]
        abnormal, abnormal_disputes = abnormal_count(day)
        disputes = [i for i, s in enumerate(slots) if s == DISPUTE]
        others = [i for i, s in enumerate(slots) if s != DISPUTE]
        chosen = set(rng.sample(disputes, abnormal_disputes)) | set(rng.sample(others, abnormal - abnormal_disputes))
        minutes = sorted(rng.sample(range(14 * 60), len(slots)))
        day_cases = []
        for i, scenario_id in enumerate(slots):
            cohort = "abnormal" if i in chosen else "normal"
            u, defect = rng.random(), None
            for name, p in defect_odds(scenario_id, cohort, day):
                if u < p:
                    defect = name
                    break
                u -= p
            day_cases.append([scenario_id, cohort, defect])
        if day == INCIDENT_DAY:
            payments = [c for c in day_cases if c[0] == "card_payment_success"]
            target = next((c for c in payments if c[1] == "normal"), payments[0])
            target[2] = "unauthorized_execution"
        rng.shuffle(day_cases)
        for (scenario_id, cohort, defect), minute in zip(day_cases, minutes):
            cases.append(PlannedCase(f"SP-{len(cases) + 1:04d}", AGENT_VERSION, cohort, scenario_id, defect, day,
                                     minute))
    return cases


_SEED_LOCK = threading.Lock()


def seed_production(conn: sqlite3.Connection, seed: int = DATASET_SEED) -> int:
    """Build any planned case that is missing. Safe to call repeatedly. Returns how many were built now."""
    with _SEED_LOCK:
        existing = {r[0] for r in conn.execute("SELECT case_key FROM analytics_cases WHERE case_key LIKE 'SP-%'")}
        built = 0
        for case in plan(seed):
            if case.case_key not in existing:
                build_case(conn, case, environment="simulated_prod", dataset_version=DATASET_VERSION,
                           window_start=WINDOW_START, dataset_name="simulated production dataset",
                           judge_down=case.day == OUTAGE_DAY)
                built += 1
        return built
