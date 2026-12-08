"""Re-evaluate the illustrative datasets with the current evaluator (Phase 15, D-124).

Run explicitly, never on its own: from the dashboards' "Re-evaluate with the current logic" button, or

    python -m backend.app.analytics.reevaluate

Only seeded conversations are re-evaluated. Their judge part is the same fixed reply the seed used (judge mode
``offline_fixture``), so no model is called. Every earlier evaluation is kept: the new one is the next version, and
the dashboards count only the latest evaluation of each conversation. Executed test runs and Tab 1 chats are left
alone, because re-judging them would call the live model; they keep the version they were evaluated with, and the
dashboards say so.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from backend.app.agents.provider import ProviderError
from backend.app.analytics import seed_production as spd
from backend.app.analytics.seed_preprod import _judge_reply
from backend.app.evaluation.engine import evaluate
from backend.app.evaluation.judge import ScriptedJudge
from backend.app.evaluation.rubric import EVALUATOR_VERSION, RUBRIC_VERSION

OUTAGE_DATE = (spd.WINDOW_START + timedelta(days=spd.OUTAGE_DAY)).date().isoformat()


def stale_seeded(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Seeded conversations whose latest evaluation was made with older logic (or that have none)."""
    return conn.execute(
        "SELECT ac.* FROM analytics_cases ac LEFT JOIN evaluations e ON e.conversation_id = ac.conversation_id "
        "AND e.version = (SELECT MAX(version) FROM evaluations x WHERE x.conversation_id = ac.conversation_id) "
        "WHERE ac.source = 'seeded' AND (e.id IS NULL OR e.evaluator_version != ? OR e.rubric_version != ?) "
        "ORDER BY ac.case_key", (EVALUATOR_VERSION, RUBRIC_VERSION)).fetchall()


def version_status(conn: sqlite3.Connection) -> dict[str, object]:
    """How many conversations in the dashboards are scored with the current logic, and how many are not."""
    rows = conn.execute(
        "SELECT ac.source, e.evaluator_version, e.rubric_version, COUNT(*) AS n FROM analytics_cases ac "
        "JOIN evaluations e ON e.conversation_id = ac.conversation_id AND e.version = "
        "(SELECT MAX(version) FROM evaluations x WHERE x.conversation_id = ac.conversation_id) "
        "GROUP BY 1, 2, 3").fetchall()
    older = [dict(r) for r in rows if (r["evaluator_version"], r["rubric_version"]) != (EVALUATOR_VERSION,
                                                                                       RUBRIC_VERSION)]
    return {"current": {"evaluator_version": EVALUATOR_VERSION, "rubric_version": RUBRIC_VERSION},
            "older_seeded": sum(r["n"] for r in older if r["source"] == "seeded"),
            "older_executed": sum(r["n"] for r in older if r["source"] != "seeded"),
            "older_versions": sorted({f"{r['evaluator_version']} / {r['rubric_version']}" for r in older})}


def reevaluate_seeded(conn: sqlite3.Connection) -> int:
    """Re-evaluate every seeded conversation not yet scored with the current logic. Returns how many."""
    done = 0
    for case in stale_seeded(conn):
        when = datetime.fromisoformat(case["created_at"])
        judge_down = case["environment"] == "simulated_prod" and case["run_date"] == OUTAGE_DATE
        reply: str | Exception = (ProviderError("unavailable", "judge model unreachable (seeded outage)")
                                  if judge_down else _judge_reply(conn, case["conversation_id"], case["planted_defect"]))
        evaluate(conn, case["conversation_id"], ScriptedJudge(replies=[reply]), lambda when=when: when)
        done += 1
    return done


if __name__ == "__main__":  # pragma: no cover - a manual maintenance command
    from backend.app.config import load_settings
    from backend.app.storage.db import connect, migrate

    connection = connect(load_settings().database_path)
    migrate(connection)
    print(f"Re-evaluated {reevaluate_seeded(connection)} seeded conversation(s) with {EVALUATOR_VERSION} / "
          f"{RUBRIC_VERSION}. Earlier evaluations are kept.")
