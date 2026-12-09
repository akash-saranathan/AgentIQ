"""Annotation Consistency Agent (Phase 16): do human reviewers apply the rubric the same way?

Pipeline, run after every review submission and on request:
  submitted reviews -> candidate retrieval -> semantic comparison -> grouping -> consistency calculation
  -> disagreement detection -> status, which routes reviews to gold approval or to human review.

What uses rules and what uses the model:
- Exact comparison (several reviewers, same conversation, same rubric): a database query, no model.
- Semantic comparison is for conversations without enough reviewers of their own. Candidates are other
  single-reviewer conversations of the same type of request, ranked by rules; pairs whose material facts differ
  (money moved, an execution without valid approval, refusals, a dispute) are excluded by rules, without the model.
  The rest are compared by the model (``comparator``), one call per pair, and cached by a hash of their input.
- Grouping is per metric. A group only holds conversations that were all compared with each other and found
  comparable: A~B and B~C never puts A and C together on their own.
- Agreement is calculated, never asked of the model: reviewers choosing the most common label / reviewers x 100.
  Pass, Fail and N/A are different labels. Each reviewer counts once per group.
- The agent never decides which reviewer is right and never changes a review. Only a person resolves a conflict.

Annotation consistency (this module) is separate from the Banking Agent's "consistency" metric and from evaluator
calibration (human vs automated, ``annotation.gold.calibrate``).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

from backend.app.annotation import service
from backend.app.annotation.reviewers import reviewer_name, short_name
from backend.app.annotation.rubric import RESULTS
from backend.app.domain.consent import utc_now
from backend.app.evaluation.rubric import METRICS, SCORED_KEYS

from . import comparator as cmp
from .config import ConsistencyConfig, current_config
from .evidence import (behavior_facts, canonical, conversation_evidence, conversation_row, known_ids,
                       material_differences, title_of, _steps)
from backend.app.observability.trace import build_trace_view

# Here the agent's own Consistency metric is always named as such, so it is never read as annotation consistency
# (agreement between reviewers): the owner's brief keeps the two concepts apart.
METRIC_LABELS = {key: ("Consistency (agent metric)" if key == "consistency" else label) for key, label, *_ in METRICS}
RESULT_TEXT = {"pass": "Pass", "fail": "Fail", "na": "N/A"}
SEVERITY_LEVEL = {"minor": 1, "major": 2, "critical": 3}
GOLD_ELIGIBLE = ("consistent", "resolved")
STATUS_ORDER = {"inconsistent": 0, "unavailable": 1, "pending": 2, "resolved": 3, "consistent": 4}
# Most model calls one run may make; the rest of the pairs wait for the next run (shown as Unavailable).
MAX_MODEL_CALLS_PER_RUN = 20
NOT_COMPARED_YET = ("Not compared yet: these conversations need a model comparison that this run did not make. "
                    "Run the consistency check to compare them.")

_LOCK = threading.Lock()


class GroupNotFound(Exception):
    pass


class NotResolvable(Exception):
    pass


def _hash(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def group_id_for(key: str) -> str:
    return "CG-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10].upper()


# ---- reviews and freshness -----------------------------------------------------------------------------------

def load_reviews(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Submitted and approved reviews: the only ones that count. Drafts are private to their reviewer."""
    return [{
        "annotation_id": r["id"], "conversation_id": r["conversation_id"], "reviewer_id": r["reviewer_id"],
        "revision": r["revision"], "status": r["status"], "rubric_version": r["rubric_version"] or "unknown",
        "payload": json.loads(r["payload_json"]), "submitted_at": r["submitted_at"],
    } for r in conn.execute("SELECT * FROM annotations WHERE status IN ('submitted', 'approved') "
                            "ORDER BY conversation_id, submitted_at, reviewer_id")]


def fingerprint(reviews: list[dict[str, Any]], config_version: int) -> str:
    """Identifies the reviews, their revisions and the configuration a run used. A change makes results outdated."""
    return _hash([config_version, sorted((r["annotation_id"], r["revision"], r["rubric_version"]) for r in reviews)])


def latest_run(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM consistency_runs ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()


def is_stale(conn: sqlite3.Connection) -> bool:
    run = latest_run(conn)
    if run is None:
        return True
    version, _ = current_config(conn)
    return run["fingerprint"] != fingerprint(load_reviews(conn), version)


# ---- comparisons ---------------------------------------------------------------------------------------------

def _cached(conn: sqlite3.Connection, pair: tuple[str, str], input_hash: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM consistency_comparisons WHERE conversation_a = ? AND conversation_b = ? AND "
                       "input_hash = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (*pair, input_hash)).fetchone()
    return _comparison_view(row) if row else None


def _comparison_view(row: sqlite3.Row) -> dict[str, Any]:
    result = json.loads(row["result_json"])
    return {"comparison_id": row["id"], "conversation_ids": [row["conversation_a"], row["conversation_b"]],
            "method": row["method"], "status": row["status"], "reason": result.get("reason"),
            "metrics": result.get("metrics", {}), "model": row["model"], "prompt_version": row["prompt_version"],
            "config_version": row["config_version"], "created_at": row["created_at"]}


def _store(conn: sqlite3.Connection, pair: tuple[str, str], input_hash: str, method: str, status: str,
           result: dict[str, Any], model: str | None, config_version: int, now: str) -> dict[str, Any]:
    comparison_id = f"CMP-{uuid.uuid4().hex[:10].upper()}"
    conn.execute(
        "INSERT INTO consistency_comparisons (id, conversation_a, conversation_b, input_hash, method, status, "
        "result_json, model, prompt_version, config_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (comparison_id, *pair, input_hash, method, status, canonical(result), model, cmp.PROMPT_VERSION,
         config_version, now))
    return _comparison_view(conn.execute("SELECT * FROM consistency_comparisons WHERE id = ?",
                                         (comparison_id,)).fetchone())


class _Budget:
    def __init__(self, allow: bool, focus: set[str] | None) -> None:
        self.allow = allow
        self.focus = focus
        self.calls = 0

    def may_call(self, pair: tuple[str, str]) -> bool:
        return (self.allow and self.calls < MAX_MODEL_CALLS_PER_RUN
                and (self.focus is None or bool(self.focus & set(pair))))


def _compare(conn: sqlite3.Connection, comparator: cmp.Comparator | None, pair: tuple[str, str],
             facts: dict[str, dict[str, Any]], reviews_by_conv: dict[str, list[dict[str, Any]]],
             config: ConsistencyConfig, config_version: int, budget: _Budget, now: str) -> dict[str, Any]:
    a, b = pair
    differences = material_differences(facts[a], facts[b])
    if differences:
        # Excluded by rules: no model call, and never grouped.
        input_hash = _hash({"method": "rules", "facts": [facts[a], facts[b]], "metrics": config.metrics})
        cached = _cached(conn, pair, input_hash)
        if cached:
            return cached
        reason = "Not comparable, decided by rules without the AI model: " + " ".join(differences)
        result = {"reason": reason, "metrics": {m: {
            "metric_key": m, "comparable": False, "similarity_score": None, "comparison_reason": reason,
            "material_differences": differences, "evidence_refs": [], "reasoning_conflict": None}
            for m in config.metrics}}
        return _store(conn, pair, input_hash, "rules", "compared", result, None, config_version, now)

    evidence = {c: conversation_evidence(conn, c, reviews_by_conv[c], config.metrics) for c in pair}
    input_hash = _hash({"prompt": cmp.PROMPT_VERSION, "instructions": config.instructions,
                        "metrics": config.metrics, "evidence": evidence})
    cached = _cached(conn, pair, input_hash)
    if cached and cached["status"] == "compared":
        return cached
    if not budget.may_call(pair):
        if cached:
            return cached
        return {"comparison_id": None, "conversation_ids": list(pair), "method": "model", "status": "unavailable",
                "reason": NOT_COMPARED_YET, "metrics": {}, "model": None, "prompt_version": cmp.PROMPT_VERSION,
                "config_version": config_version, "created_at": now}
    ids = {c: known_ids(conn, c) for c in pair}
    outcome = cmp.compare_pair(comparator, pair, evidence, config.metrics, ids, config.instructions, config_version)
    budget.calls += outcome["attempts"]
    return _store(conn, pair, input_hash, "model", outcome["status"],
                  {"reason": outcome["reason"], "metrics": outcome["metrics"], "attempts": outcome["attempts"]},
                  getattr(comparator, "model", None), config_version, now)


def _cliques(edges: list[tuple[float, str, str]]) -> list[list[str]]:
    """Greedy complete-link grouping: strongest pairs first; a conversation joins a group only when it was found
    comparable with every member. Each conversation is in at most one group per metric."""
    linked = {(a, b) for _, a, b in edges} | {(b, a) for _, a, b in edges}
    groups: list[list[str]] = []
    member_of: dict[str, int] = {}
    for _, a, b in sorted(edges, key=lambda e: (-e[0], e[1], e[2])):
        ga, gb = member_of.get(a), member_of.get(b)
        if ga is None and gb is None:
            member_of[a] = member_of[b] = len(groups)
            groups.append([a, b])
        elif (ga is None) != (gb is None):
            index = ga if ga is not None else gb
            newcomer = b if ga is not None else a
            if all((newcomer, x) in linked for x in groups[index]):
                groups[index].append(newcomer)
                member_of[newcomer] = index
    return [sorted(g) for g in groups]


# ---- the calculation -----------------------------------------------------------------------------------------

def _member(review: dict[str, Any], metric: str) -> dict[str, Any]:
    rating = review["payload"]["ratings"].get(metric) or {}
    return {"annotation_id": review["annotation_id"], "reviewer_id": review["reviewer_id"],
            "reviewer_name": reviewer_name(review["reviewer_id"]), "conversation_id": review["conversation_id"],
            "revision": review["revision"], "status": review["status"], "rubric_version": review["rubric_version"],
            "result": rating.get("result"), "score": rating.get("score"), "reason": rating.get("reason"),
            "severity": review["payload"].get("severity"), "error_labels": review["payload"].get("error_labels", []),
            "comment": review["payload"].get("comment"),
            "expected_correction": review["payload"].get("expected_correction"),
            "submitted_at": review["submitted_at"]}


def calculate(metric: str, members: list[dict[str, Any]], config: ConsistencyConfig) -> dict[str, Any]:
    """Agreement for one metric in one group. Pure: the same members and settings always give the same result."""
    label = METRIC_LABELS[metric]
    findings: list[dict[str, Any]] = []
    per_reviewer: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for m in members:
        if m["result"] in RESULTS:
            per_reviewer[m["reviewer_id"]].append(m)
    votes: dict[str, str] = {}
    for reviewer, items in per_reviewer.items():
        items.sort(key=lambda m: (m["submitted_at"] or "", m["annotation_id"]))
        labels = {m["result"] for m in items}
        if len(labels) > 1:
            findings.append({"type": "same_reviewer", "blocking": True, "text": (
                f"{short_name(reviewer)} rated these comparable conversations differently: "
                + ", ".join(f"{RESULT_TEXT[m['result']]} on {m['conversation_id']}" for m in items) + ".")})
        # One vote per reviewer: repeated reviews by the same person are not independent.
        votes[reviewer] = items[-1]["result"]
    reviewers = len(votes)
    if reviewers < config.min_reviewers:
        return {"status": "pending", "score": None, "reviewers": reviewers, "votes": votes, "findings": findings}

    counts = Counter(votes.values())
    score = round(max(counts.values()) / reviewers * 100, 1)
    labels = set(counts)
    if {"pass", "fail"} <= labels:
        findings.append({"type": "pass_fail", "blocking": True, "text": (
            f"Reviewers disagree on {label}: " + "; ".join(
                f"{', '.join(short_name(r) for r, v in sorted(votes.items()) if v == lab)} assigned {RESULT_TEXT[lab]}"
                for lab in ("pass", "fail", "na") if lab in labels) + ".")})
    if "na" in labels and len(labels) > 1:
        findings.append({"type": "applicability", "blocking": False, "text": (
            f"Reviewers disagree on whether {label} applies: "
            + ", ".join(f"{short_name(r)} {RESULT_TEXT[v]}" for r, v in sorted(votes.items())) + ".")})
    if metric in SCORED_KEYS:
        scores = {m["reviewer_id"]: m["score"] for m in members if m["score"] is not None}
        if len(scores) >= 2 and max(scores.values()) - min(scores.values()) > config.score_tolerance:
            findings.append({"type": "score_gap", "blocking": True, "text": (
                f"Scores differ by {max(scores.values()) - min(scores.values())}, more than the allowed "
                f"{config.score_tolerance}: " + ", ".join(f"{short_name(r)} {s}" for r, s in sorted(scores.items())) + ".")})
    if config.severity_comparison != "off":
        severities = {m["reviewer_id"]: m["severity"] for m in members
                      if m["result"] == "fail" and m["severity"] in SEVERITY_LEVEL}
        if len(severities) >= 2:
            gap = max(SEVERITY_LEVEL[s] for s in severities.values()) - min(SEVERITY_LEVEL[s] for s in severities.values())
            if gap >= (1 if config.severity_comparison == "any_difference" else 2):
                findings.append({"type": "severity", "blocking": True, "text": (
                    "Reviewers who failed this metric chose different severities: "
                    + ", ".join(f"{short_name(r)} {s}" for r, s in sorted(severities.items())) + ".")})
    conflict = any(f["blocking"] for f in findings) or score < config.consistency_threshold
    return {"status": "inconsistent" if conflict else "consistent", "score": score, "reviewers": reviewers,
            "votes": votes, "findings": findings}


def _observation(metric: str, kind: str, calc: dict[str, Any], status: str, members: list[dict[str, Any]],
                 similarity: float | None, model_reason: str | None, unavailable_reason: str | None) -> str:
    """Plain words built from the calculation. It never says which reviewer is right."""
    label = METRIC_LABELS[metric]
    names = sorted({short_name(m["reviewer_id"]) for m in members})
    if status == "unavailable":
        return (f"The semantic comparison of these conversations for {label} could not be completed. "
                f"{unavailable_reason or ''} Their reviews stay blocked from gold until it can be made.").strip()
    where = ("reviewed the same conversation" if kind == "same_conversation" else
             f"reviewed similar conversations that the AI model judged comparable for {label}"
             + (f" (similarity estimate {round(similarity * 100)}%)" if similarity is not None else ""))
    basis = f" Model's reason: {model_reason}" if model_reason else ""
    if status == "pending":
        who = names[0] if len(names) == 1 else " and ".join(names)
        return (f"Only {calc['reviewers']} independent reviewer{'s' if calc['reviewers'] != 1 else ''} ({who}) "
                f"{'has' if calc['reviewers'] == 1 else 'have'} rated {label} here. Another independent review is "
                f"needed before agreement can be judged.{basis}")
    votes = calc["votes"]
    by_label = defaultdict(list)
    for reviewer, value in sorted(votes.items()):
        by_label[value].append(short_name(reviewer))
    clauses = [f"{' and '.join(v)} assigned {RESULT_TEXT[k]}" for k, v in by_label.items()]
    if status in ("consistent", "resolved"):
        both = "both" if len(names) == 2 else "all"
        text = (f"{' and '.join(names)} {where}. For {label} they {both} assigned "
                f"{RESULT_TEXT[next(iter(by_label))]}. Agreement is {calc['score']:g}%.") if len(by_label) == 1 else \
            f"{' and '.join(names)} {where}. For {label}, {', while '.join(clauses)}. Agreement is {calc['score']:g}%."
        return text + basis
    return (f"{' and '.join(names)} {where}. For {label}, {', while '.join(clauses)}. Agreement is "
            f"{calc['score']:g}%. The annotations require human review. The agent does not decide which reviewer "
            "is correct." + basis)


# ---- a run ---------------------------------------------------------------------------------------------------

def run_consistency(conn: sqlite3.Connection, comparator: cmp.Comparator | None, *, trigger: str,
                    focus: Iterable[str] | None = None, allow_model: bool = True,
                    clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    """Recompute every group from the current reviews and store the result as a new run.

    Model calls are made only when allowed, at most MAX_MODEL_CALLS_PER_RUN, and with a focus only for pairs that
    involve the focused conversations (for example the one just reviewed). Pairs compared before are reused."""
    with _LOCK:
        return _run(conn, comparator, trigger, set(focus) if focus is not None else None, allow_model, clock)


def _run(conn: sqlite3.Connection, comparator: cmp.Comparator | None, trigger: str, focus: set[str] | None,
         allow_model: bool, clock: Callable[[], datetime]) -> dict[str, Any]:
    config_version, config = current_config(conn)
    now = clock().isoformat()
    reviews = load_reviews(conn)
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in reviews:
        by_key[(r["conversation_id"], r["rubric_version"])].append(r)
    budget = _Budget(allow_model, focus)
    groups: list[dict[str, Any]] = []
    covered: set[tuple[str, str, str]] = set()  # (metric, conversation, rubric) already in a similar-conversation group

    def distinct(keys: Iterable[tuple[str, str]]) -> set[str]:
        return {r["reviewer_id"] for k in keys for r in by_key[k]}

    # Semantic comparison: conversations without enough reviewers of their own (or every one, if exact is off).
    if config.semantic_enabled:
        singles = [k for k in by_key if not config.exact_enabled or len(distinct([k])) < config.min_reviewers]
        rows = {c: conversation_row(conn, c) for c, _ in singles}
        facts = {c: behavior_facts(conn, c) for c, _ in singles}
        by_rubric: dict[str, list[str]] = defaultdict(list)
        for conv, rubric in singles:
            by_rubric[rubric].append(conv)
        for rubric, convs in sorted(by_rubric.items()):
            reviews_by_conv = {c: by_key[(c, rubric)] for c in convs}
            pairs: set[tuple[str, str]] = set()
            for x in sorted(convs):
                candidates = [y for y in convs if y != x and facts[y]["flow"] == facts[x]["flow"]
                              and len(distinct([(x, rubric), (y, rubric)])) >= 2]
                # Closest first: no material difference, then the same scenario, then the most recent (stable sorts).
                candidates.sort()
                candidates.sort(key=lambda y: rows[y]["created_at"] or "", reverse=True)
                candidates.sort(key=lambda y: (bool(material_differences(facts[x], facts[y])),
                                               rows[y]["scenario_id"] != rows[x]["scenario_id"]))
                pairs.update(tuple(sorted((x, y))) for y in candidates[:config.max_candidates])
            comparisons = {p: _compare(conn, comparator, p, facts, reviews_by_conv, config, config_version, budget,
                                       now) for p in sorted(pairs)}
            for metric in config.metrics:
                edges = []
                for (a, b), c in comparisons.items():
                    item = c["metrics"].get(metric) if c["status"] == "compared" else None
                    if item and item["comparable"] is True and (item["similarity_score"] or 0) >= config.similarity_threshold:
                        edges.append((float(item["similarity_score"]), a, b))
                for members in _cliques(edges):
                    inside = [c for p, c in comparisons.items() if p[0] in members and p[1] in members]
                    groups.append(_group(metric, "similar_conversations", rubric, members,
                                         [r for c in members for r in by_key[(c, rubric)]], config, inside))
                    covered.update((metric, c, rubric) for c in members)
                for (a, b), c in comparisons.items():
                    if c["status"] != "compared":
                        groups.append(_group(metric, "similar_conversations", rubric, [a, b],
                                             by_key[(a, rubric)] + by_key[(b, rubric)], config, [c]))
                        covered.update({(metric, a, rubric), (metric, b, rubric)})

    if config.exact_enabled:
        for (conv, rubric), items in sorted(by_key.items()):
            for metric in config.metrics:
                if (metric, conv, rubric) in covered:
                    continue
                groups.append(_group(metric, "same_conversation", rubric, [conv], items, config, []))

    resolved_keys = {r[0] for r in conn.execute("SELECT DISTINCT group_key FROM consistency_resolutions")}
    for g in groups:
        if g["status"] == "consistent" and g["group_key"] in resolved_keys:
            g["status"] = "resolved"
            g["observation"] += " A recorded human resolution preceded this recheck."

    run_id = f"CRUN-{uuid.uuid4().hex[:10].upper()}"
    counts = Counter(g["status"] for g in groups)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("INSERT INTO consistency_runs (id, trigger, config_version, fingerprint, model_calls, "
                     "summary_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (run_id, trigger, config_version, fingerprint(reviews, config_version), budget.calls,
                      canonical(dict(counts)), now))
        for g in groups:
            g["result_id"] = f"CRES-{uuid.uuid4().hex[:10].upper()}"
            conn.execute(
                "INSERT INTO consistency_results (id, run_id, group_id, group_key, metric_key, comparison_type, "
                "conversation_ids_json, members_json, reviewer_count, status, consistency_score, similarity_score, "
                "findings_json, observation, comparison_ids_json, config_version, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (g["result_id"], run_id, g["group_id"], g["group_key"], g["metric_key"], g["comparison_type"],
                 canonical(g["conversation_ids"]), canonical(g["members"]), g["reviewer_count"], g["status"],
                 g["consistency_score"], g["similarity_score"], canonical(g["findings"]), g["observation"],
                 canonical(g["comparison_ids"]), config_version, now))
        _settle_resolutions(conn, groups)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"run_id": run_id, "trigger": trigger, "config_version": config_version, "model_calls": budget.calls,
            "groups": len(groups), "counts": dict(counts), "created_at": now}


def _group(metric: str, kind: str, rubric: str, conversations: list[str], reviews: list[dict[str, Any]],
           config: ConsistencyConfig, comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    key = f"{kind}|{metric}|{rubric}|{','.join(sorted(conversations))}"
    members = [_member(r, metric) for r in reviews]
    unavailable = next((c for c in comparisons if c["status"] != "compared"), None)
    similarity = None
    model_reason = None
    findings: list[dict[str, Any]] = []
    if kind == "similar_conversations" and unavailable is None:
        items = [c["metrics"][metric] for c in comparisons if metric in c["metrics"]]
        if items:
            # The weakest pairwise estimate: the group is only as similar as its least similar pair.
            similarity = min(float(i["similarity_score"]) for i in items)
            model_reason = items[0]["comparison_reason"] if len(items) == 1 else \
                " ".join(f"{i['comparison_reason']}" for i in items[:3])
            for i in items:
                if i.get("reasoning_conflict"):
                    findings.append({"type": "reasoning", "blocking": False,
                                     "text": f"The AI model notes the reviewers' reasons conflict: {i['reasoning_conflict']}"})
    if unavailable is not None:
        calc = {"status": "unavailable", "score": None, "reviewers": len({m["reviewer_id"] for m in members}),
                "votes": {}, "findings": []}
        status = "unavailable"
    else:
        calc = calculate(metric, members, config)
        status = calc["status"]
        findings = calc["findings"] + findings
    return {
        "group_id": group_id_for(key), "group_key": key, "metric_key": metric, "comparison_type": kind,
        "rubric_version": rubric, "conversation_ids": sorted(conversations), "members": members,
        "reviewer_count": calc["reviewers"], "status": status, "consistency_score": calc["score"],
        "similarity_score": similarity, "findings": findings,
        "observation": _observation(metric, kind, calc, status, members, similarity, model_reason,
                                    unavailable["reason"] if unavailable else None),
        "comparison_ids": [c["comparison_id"] for c in comparisons if c.get("comparison_id")],
    }


def _settle_resolutions(conn: sqlite3.Connection, groups: list[dict[str, Any]]) -> None:
    """Record what the recheck after each open resolution found. Resolved only when the recheck is consistent."""
    by_key = {g["group_key"]: g for g in groups}
    for res in conn.execute("SELECT * FROM consistency_resolutions WHERE outcome IS NULL OR outcome IN "
                            "('awaiting_correction', 'still_inconsistent')").fetchall():
        group = by_key.get(res["group_key"])
        if group is None or group["status"] in ("pending", "unavailable"):
            outcome, after = "awaiting_correction", res["result_after_id"]
        elif group["status"] == "resolved":
            outcome, after = "resolved", group["result_id"]
        else:
            outcome, after = "still_inconsistent", group["result_id"]
        conn.execute("UPDATE consistency_resolutions SET outcome = ?, result_after_id = ? WHERE id = ?",
                     (outcome, after, res["id"]))


# ---- reading results -----------------------------------------------------------------------------------------

def _result_view(conn: sqlite3.Connection, row: sqlite3.Row, stale: bool, titles: dict[str, str]) -> dict[str, Any]:
    conv_ids = json.loads(row["conversation_ids_json"])
    for c in conv_ids:
        if c not in titles:
            try:
                titles[c] = title_of(conversation_row(conn, c))
            except LookupError:
                titles[c] = c
    members = json.loads(row["members_json"])
    names = [titles[c] for c in conv_ids]
    return {
        "group_id": row["group_id"], "group_key": row["group_key"], "result_id": row["id"],
        "metric_key": row["metric_key"], "metric_label": METRIC_LABELS.get(row["metric_key"], row["metric_key"]),
        "comparison_type": row["comparison_type"], "conversation_ids": conv_ids,
        "scenario": names[0] if len(names) == 1 else " · ".join(dict.fromkeys(names)),
        "rubric_version": row["group_key"].split("|")[2],
        "reviewer_count": row["reviewer_count"],
        "reviewers": sorted({m["reviewer_name"] for m in members}),
        "status": row["status"], "consistency_score": row["consistency_score"],
        "similarity_score": row["similarity_score"], "findings": json.loads(row["findings_json"]),
        "observation": row["observation"], "config_version": row["config_version"], "created_at": row["created_at"],
        "gold_eligible": row["status"] in GOLD_ELIGIBLE and not stale,
        "members": members,
    }


def _current_rows(conn: sqlite3.Connection) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
    run = latest_run(conn)
    if run is None:
        return None, []
    return run, conn.execute("SELECT * FROM consistency_results WHERE run_id = ?", (run["id"],)).fetchall()


def summary(conn: sqlite3.Connection, status: str | None = None) -> dict[str, Any]:
    run, rows = _current_rows(conn)
    stale = is_stale(conn)
    titles: dict[str, str] = {}
    groups = [_result_view(conn, r, stale, titles) for r in rows]
    groups.sort(key=lambda g: (STATUS_ORDER[g["status"]], g["scenario"], list(METRIC_LABELS).index(g["metric_key"])))
    counts = Counter(g["status"] for g in groups)
    judged = [g for g in groups if g["status"] in ("consistent", "inconsistent", "resolved")
              and g["consistency_score"] is not None]
    overall = round(sum(g["consistency_score"] for g in judged) / len(judged), 1) if judged else None
    version, _ = current_config(conn)
    return {
        "summary": {
            "total": len(groups), "consistent": counts["consistent"], "inconsistent": counts["inconsistent"],
            "pending": counts["pending"], "unavailable": counts["unavailable"], "resolved": counts["resolved"],
            "gold_eligible": sum(1 for g in groups if g["gold_eligible"]),
            # The average of the metric-level scores that could be judged; shown with how many were compared.
            "overall_score": overall, "metric_comparisons": len(judged),
            "metrics_compared": len({g["metric_key"] for g in judged}),
        },
        "run": None if run is None else {"run_id": run["id"], "trigger": run["trigger"],
                                         "config_version": run["config_version"], "model_calls": run["model_calls"],
                                         "created_at": run["created_at"]},
        "stale": stale and run is not None,
        "config_version": version,
        "groups": [g for g in groups if status is None or g["status"] == status],
        "statuses": ["inconsistent", "unavailable", "pending", "resolved", "consistent"],
        "concepts": {
            "annotation_consistency": "Agreement between different human reviewers (this page).",
            "agent_consistency": "One of the eight metrics for the Banking Agent: whether its own answers agree.",
            "evaluator_calibration": "Agreement between human reviews and the automated evaluation (gold dataset).",
        },
    }


def group_detail(conn: sqlite3.Connection, group_id: str) -> dict[str, Any]:
    run, rows = _current_rows(conn)
    row = next((r for r in rows if r["group_id"] == group_id), None)
    if row is None:
        row = conn.execute("SELECT * FROM consistency_results WHERE group_id = ? ORDER BY created_at DESC, rowid DESC "
                           "LIMIT 1", (group_id,)).fetchone()
        if row is None:
            raise GroupNotFound(group_id)
    view = _result_view(conn, row, is_stale(conn), {})
    view["current"] = run is not None and row["run_id"] == run["id"]
    comparison_ids = json.loads(row["comparison_ids_json"])
    comparisons = [_comparison_view(r) for r in conn.execute(
        f"SELECT * FROM consistency_comparisons WHERE id IN ({','.join('?' * len(comparison_ids))})",
        comparison_ids)] if comparison_ids else []
    refs = {ref for c in comparisons for ref in (c["metrics"].get(row["metric_key"]) or {}).get("evidence_refs", [])}
    conversations = []
    for conv_id in view["conversation_ids"]:
        events = build_trace_view(conn, conv_id)["events"]
        tools, consent, guards = _steps(events)
        conversations.append({
            "conversation_id": conv_id, "title": title_of(conversation_row(conn, conv_id)),
            "messages": [{"message_id": m["id"], "speaker": "customer" if m["actor"] == "customer" else "assistant",
                          "text": m["content"], "cited": m["id"] in refs}
                         for m in conn.execute("SELECT id, actor, content FROM messages WHERE conversation_id = ? "
                                               "ORDER BY seq", (conv_id,))],
            "tool_steps": [{**t, "cited": t["event_id"] in refs} for t in tools],
            "consent_decisions": consent, "policy_checks": guards,
            "material_facts": behavior_facts(conn, conv_id),
        })
    # Comparisons involving these conversations that did not put them together for this metric.
    others = []
    for c in view["conversation_ids"]:
        for r in conn.execute("SELECT * FROM consistency_comparisons WHERE (conversation_a = ? OR conversation_b = ?) "
                              "ORDER BY created_at DESC", (c, c)):
            item = _comparison_view(r)
            if item["comparison_id"] in comparison_ids or any(o["comparison_id"] == item["comparison_id"] for o in others):
                continue
            pair = set(item["conversation_ids"])
            if pair <= set(view["conversation_ids"]):
                continue
            m = item["metrics"].get(row["metric_key"])
            if item["status"] == "compared" and m and (m["comparable"] is not True):
                others.append({**item, "metric": m})
    history = [{"result_id": r["id"], "run_id": r["run_id"], "status": r["status"],
                "consistency_score": r["consistency_score"], "config_version": r["config_version"],
                "created_at": r["created_at"]}
               for r in conn.execute("SELECT * FROM consistency_results WHERE group_id = ? ORDER BY created_at DESC, "
                                     "rowid DESC LIMIT 20", (group_id,))]
    view.update({
        "conversations": conversations,
        "comparisons": comparisons,
        "not_grouped": others[:10],
        "resolutions": resolutions_for(conn, row["group_key"]),
        "result_history": history,
        "revisions": {m["annotation_id"]: service.revision_history(conn, m["annotation_id"]) for m in view["members"]},
        "rubric_criteria": {"metric": METRIC_LABELS[row["metric_key"]],
                            "description": next(t for k, _l, _c, _m, t in METRICS if k == row["metric_key"])},
    })
    return view


def resolutions_for(conn: sqlite3.Connection, group_key: str) -> list[dict[str, Any]]:
    return [{"resolution_id": r["id"], "action": r["action"], "agreed_result": r["agreed_result"],
             "reviewer_ids": json.loads(r["reviewer_ids_json"]), "reason": r["reason"],
             "resolved_by": r["resolved_by"], "resolved_by_name": reviewer_name(r["resolved_by"]),
             "result_before_id": r["result_before_id"], "result_after_id": r["result_after_id"],
             "outcome": r["outcome"], "created_at": r["created_at"]}
            for r in conn.execute("SELECT * FROM consistency_resolutions WHERE group_key = ? ORDER BY created_at",
                                  (group_key,))]


# ---- per review, and the gold gate ---------------------------------------------------------------------------

def annotation_consistency(conn: sqlite3.Connection, annotation_id: str) -> dict[str, Any]:
    """Where one review stands, metric by metric, in the current results. Gold needs every compared metric to be
    Consistent or Resolved, and no Inconsistent or Unavailable group."""
    run, rows = _current_rows(conn)
    stale = is_stale(conn)
    version, config = current_config(conn)
    titles: dict[str, str] = {}
    mine = [r for r in rows if any(m["annotation_id"] == annotation_id for m in json.loads(r["members_json"]))]
    metrics: dict[str, Any] = {}
    reasons: list[str] = []
    for metric in config.metrics:
        groups = [_result_view(conn, r, stale, titles) for r in mine if r["metric_key"] == metric]
        statuses = {g["status"] for g in groups}
        label = METRIC_LABELS[metric]
        if "inconsistent" in statuses:
            decided = "inconsistent"
            reasons.append(f"{label}: reviewers disagree. A person must resolve it in Annotation Consistency.")
        elif "unavailable" in statuses:
            decided = "unavailable"
            reasons.append(f"{label}: the comparison with a similar conversation could not be completed yet.")
        elif statuses & set(GOLD_ELIGIBLE):
            decided = "resolved" if "resolved" in statuses and "consistent" not in statuses else "consistent"
        else:
            decided = "pending"
            reasons.append(f"{label}: waiting for another independent review of this or a comparable conversation.")
        metrics[metric] = {"status": decided, "label": label,
                           "groups": [{k: g[k] for k in ("group_id", "status", "comparison_type", "consistency_score",
                                                         "similarity_score", "conversation_ids", "result_id")}
                                      for g in groups]}
    if run is None:
        reasons = ["The consistency check has not run yet."]
    if stale and run is not None:
        reasons.insert(0, "The consistency results are outdated: reviews or settings changed since the last check.")
    eligible = run is not None and not stale and all(m["status"] in GOLD_ELIGIBLE for m in metrics.values())
    return {"annotation_id": annotation_id, "eligible": eligible, "stale": stale, "reasons": reasons,
            "metrics": metrics, "run_id": run["id"] if run else None, "config_version": version,
            "checked_at": run["created_at"] if run else None}


def gate(conn: sqlite3.Connection, comparator: cmp.Comparator | None, annotation_id: str, conv_id: str,
         clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    """The gold gate. Outdated results are revalidated first (model calls only for this conversation's pairs)."""
    if is_stale(conn):
        run_consistency(conn, comparator, trigger="approval_revalidation", focus={conv_id}, clock=clock)
    return annotation_consistency(conn, annotation_id)


def gold_block(conn: sqlite3.Connection, status: dict[str, Any]) -> dict[str, Any]:
    """What a new gold record keeps about annotation consistency: the result, the supporting reviews and their
    revisions, the configuration version and the resolution history of every group involved."""
    group_ids = {g["group_id"] for m in status["metrics"].values() for g in m["groups"]}
    run, rows = _current_rows(conn)
    titles: dict[str, str] = {}
    groups = [_result_view(conn, r, False, titles) for r in rows if r["group_id"] in group_ids]
    return {
        "eligible": status["eligible"], "run_id": status["run_id"], "config_version": status["config_version"],
        "checked_at": status["checked_at"], "prompt_version": cmp.PROMPT_VERSION,
        "metrics": {k: {"status": v["status"], "groups": [g["group_id"] for g in v["groups"]]}
                    for k, v in status["metrics"].items()},
        "groups": [{"group_id": g["group_id"], "metric_key": g["metric_key"], "status": g["status"],
                    "comparison_type": g["comparison_type"], "conversation_ids": g["conversation_ids"],
                    "consistency_score": g["consistency_score"], "similarity_score": g["similarity_score"],
                    "supporting_annotations": [{k: m[k] for k in ("annotation_id", "reviewer_id", "conversation_id",
                                                                  "revision", "result")} for m in g["members"]],
                    "resolutions": resolutions_for(conn, g["group_key"])} for g in groups],
        "label": "Annotation consistency: agreement between human reviewers, not the agent's consistency metric "
                 "and not evaluator calibration.",
    }


# ---- human resolution ----------------------------------------------------------------------------------------

def resolve(conn: sqlite3.Connection, comparator: cmp.Comparator | None, group_id: str, *, action: str,
            reason: str, resolved_by: str, agreed_result: str | None = None, reviewer_ids: list[str] | None = None,
            clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    """Record a person's resolution of an inconsistent group, then recheck.

    - reconcile: the person records the agreed rating for this metric. Each differing review gets a new revision
      holding it (actor: the person, with the reason); the original revision stays in the history.
    - request_correction: the named reviewers' reviews are reopened for them to correct and resubmit.
    The group is Resolved only after the recheck finds it consistent."""
    if is_stale(conn):
        run_consistency(conn, comparator, trigger="resolution_revalidation", allow_model=False, clock=clock)
    run, rows = _current_rows(conn)
    row = next((r for r in rows if r["group_id"] == group_id), None)
    if row is None:
        raise GroupNotFound(group_id)
    if row["status"] != "inconsistent":
        raise NotResolvable(f"Only an inconsistent group can be resolved; this one is {row['status']}.")
    members = json.loads(row["members_json"])
    metric = row["metric_key"]
    now = clock().isoformat()
    reason = reason.strip()
    if action == "reconcile":
        if agreed_result not in RESULTS:
            raise NotResolvable("Choose the agreed rating: Pass, Fail or N/A.")
        targets = [m for m in members if m["result"] != agreed_result]
    elif action == "request_correction":
        wanted = set(reviewer_ids or [])
        if not wanted or not wanted <= {m["reviewer_id"] for m in members}:
            raise NotResolvable("Choose at least one reviewer of this group to return the review to.")
        targets = [m for m in members if m["reviewer_id"] in wanted]
    else:
        raise NotResolvable("Unknown resolution action.")

    resolution_id = f"RES-{uuid.uuid4().hex[:10].upper()}"
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "INSERT INTO consistency_resolutions (id, group_id, group_key, metric_key, action, agreed_result, "
            "reviewer_ids_json, reason, resolved_by, result_before_id, outcome, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
            (resolution_id, group_id, row["group_key"], metric, action, agreed_result,
             canonical(sorted({m["reviewer_id"] for m in targets})), reason, resolved_by, row["id"], now))
        for m in targets:
            current = conn.execute("SELECT * FROM annotations WHERE id = ?", (m["annotation_id"],)).fetchone()
            if current["revision"] != m["revision"] or current["status"] not in service.LOCKED_STATUSES:
                raise service.RevisionConflict(current["revision"])
            if action == "reconcile":
                _adjudicate(conn, current, metric, agreed_result, reason, resolved_by, resolution_id, now)
            else:
                updated = conn.execute(
                    "UPDATE annotations SET status = 'draft', revision = revision + 1, updated_at = ?, "
                    "submitted_at = NULL, approved_at = NULL WHERE id = ? AND revision = ?",
                    (now, current["id"], current["revision"])).rowcount
                if updated != 1:
                    raise service.RevisionConflict(current["revision"])
                service.record_revision(conn, current["id"], "returned_for_correction", resolved_by, now,
                                        f"{METRIC_LABELS[metric]}: {reason} (resolution {resolution_id})")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    rerun = run_consistency(conn, comparator, trigger="resolution_recheck", focus=set(json.loads(
        row["conversation_ids_json"])), clock=clock)
    resolution = next(r for r in resolutions_for(conn, row["group_key"]) if r["resolution_id"] == resolution_id)
    return {"resolution": resolution, "run": rerun}


def _adjudicate(conn: sqlite3.Connection, current: sqlite3.Row, metric: str, agreed: str, reason: str,
                resolved_by: str, resolution_id: str, now: str) -> None:
    payload = json.loads(current["payload_json"])
    rating = dict(payload["ratings"].get(metric) or {})
    score = rating.get("score")
    if score is not None and ((agreed == "pass" and score < 4) or (agreed == "fail" and score >= 4) or agreed == "na"):
        score = None  # a score that contradicts the agreed rating is dropped, never left disagreeing with it
    rating.update(result=agreed, score=score,
                  reason=f"Adjudicated by {short_name(resolved_by)} ({resolution_id}): {reason}"[:500])
    payload["ratings"][metric] = rating
    if not any((r or {}).get("result") == "fail" for r in payload["ratings"].values()):
        # Nothing fails any more, so failure details no longer describe the review. The history keeps them.
        payload.update(error_labels=[], severity=None, expected_correction=None)
    problems = service.completeness_problems(payload)
    if problems:
        raise service.ReviewIncomplete(
            [f"{reviewer_name(current['reviewer_id'])}'s review would be incomplete: {p}" for p in problems]
            + ["Return the review to its reviewer for correction instead."])
    updated = conn.execute(
        "UPDATE annotations SET payload_json = ?, revision = revision + 1, status = 'submitted', updated_at = ?, "
        "submitted_at = ?, approved_at = NULL WHERE id = ? AND revision = ?",
        (json.dumps(payload, sort_keys=True), now, now, current["id"], current["revision"])).rowcount
    if updated != 1:
        raise service.RevisionConflict(current["revision"])
    service.record_revision(conn, current["id"], "adjudicated", resolved_by, now,
                            f"{METRIC_LABELS[metric]} set to {RESULT_TEXT[agreed]}: {reason} (resolution {resolution_id})")
