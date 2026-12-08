"""Migration 0009 rebuilds `conversations`. A populated database must keep every row and every reference."""

import shutil

from backend.app.annotation import gold, service
from backend.app.annotation.seed import seed_illustrative_cases
from backend.app.evaluation.rubric import METRICS
from backend.app.storage import db as db_module
from backend.app.storage.db import connect, migrate

TABLES = ["conversations", "messages", "tool_calls", "trace_events", "evaluations", "annotation_cases",
          "annotations", "gold_records", "snapshots"]


def _counts(conn):
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}


def _old_evaluation(conn, conv):
    """An evaluation as the 0008-era code stored it (no details column yet), so the upgrade carries a real one."""
    eval_id = "EVAL-OLD0008"
    conn.execute("INSERT INTO evaluations (id, conversation_id, version, evaluator_version, rubric_version, input_hash, "
                 "verdict, critical_failure, judge_mode, illustrative_pass_rate, created_at) VALUES (?, ?, 1, 'eval-1.0', "
                 "'rubric-1.0', 'x', 'INCOMPLETE', 0, 'unavailable', NULL, '2026-12-01T09:00:00+00:00')", (eval_id, conv))
    for key, _label, category, *_ in METRICS:
        conn.execute("INSERT INTO evaluation_metrics (evaluation_id, metric_key, category, method, status, score, "
                     "reason, evidence_refs, severity) VALUES (?, ?, ?, 'Rules', 'unavailable', NULL, 'old', '[]', "
                     "'none')", (eval_id, key, category))


def test_upgrade_to_0009_keeps_every_row_and_reference(tmp_path, monkeypatch):
    old_dir = tmp_path / "migrations_0001_0008"
    old_dir.mkdir()
    for path in db_module.MIGRATIONS_DIR.glob("*.sql"):
        if path.name < "0009":
            shutil.copy(path, old_dir / path.name)
    conn = connect(tmp_path / "upgrade9.db")
    try:
        monkeypatch.setattr(db_module, "MIGRATIONS_DIR", old_dir)
        assert migrate(conn)[-1] == "0008_test_agents"
        seed_illustrative_cases(conn)
        conv = conn.execute("SELECT conversation_id FROM annotation_cases ORDER BY case_key LIMIT 1").fetchone()[0]
        _old_evaluation(conn, conv)
        ratings = {k: {"result": "pass", "score": None, "reason": None} for k, *_ in METRICS}
        payload = {"ratings": ratings, "error_labels": [], "severity": None, "expected_correction": None,
                   "comment": "ok"}
        saved = service.save_draft(conn, conv, 0, payload)
        submitted = service.submit(conn, conv, saved["revision"])
        gold.approve(conn, conv, submitted["revision"])
        before = _counts(conn)
        row_before = dict(conn.execute("SELECT * FROM conversations WHERE id = ?", (conv,)).fetchone())

        monkeypatch.undo()
        assert migrate(conn)[0] == "0009_test_runs"  # later migrations may follow
        after = _counts(conn)
        row_after = dict(conn.execute("SELECT * FROM conversations WHERE id = ?", (conv,)).fetchone())

        assert after == before and before["messages"] > 0 and before["gold_records"] == 1
        assert row_after == row_before
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1  # switched back on
        # The rebuilt table accepts the new labels and still refuses unknown ones.
        conn.execute("UPDATE conversations SET environment = 'preprod' WHERE id = ?", (conv,))
        try:
            conn.execute("UPDATE conversations SET environment = 'production' WHERE id = ?", (conv,))
            raise AssertionError("an unknown environment was accepted")
        except Exception as exc:  # sqlite3.IntegrityError
            assert "CHECK" in str(exc)
        # Child references still resolve to the rebuilt table.
        child = conn.execute("SELECT * FROM pragma_foreign_key_list('messages')").fetchall()
        assert any(r["table"] == "conversations" for r in child)
    finally:
        conn.close()
