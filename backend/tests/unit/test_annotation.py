import json

import pytest

from backend.app.agents.provider import ScriptedProvider, ModelTurn
from backend.app.agents.banking_agent import Agent1Service
from backend.app.annotation import service
from backend.app.annotation.seed import CASES, seed_illustrative_cases
from backend.app.domain.fixtures import FIXTURE_CLOCK
from backend.app.evaluation.rubric import METRICS
from backend.app.observability.trace import build_trace_view
from backend.app.storage.db import connect, migrate

METRIC_KEYS = [key for key, *_ in METRICS]


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "review.db")
    migrate(conn)
    yield conn
    conn.close()


def passing_ratings():
    return {k: {"result": "pass", "score": None, "reason": None} for k in METRIC_KEYS}


def complete_payload(**over):
    payload = {"ratings": passing_ratings(), "error_labels": [], "severity": None,
               "expected_correction": None, "comment": "Looks right."}
    payload.update(over)
    return payload


def case_ids(db):
    return {row[0]: row[1] for row in db.execute("SELECT case_key, conversation_id FROM annotation_cases")}


def snapshot_of(db, conv_id):
    messages = [tuple(r) for r in db.execute(
        "SELECT id, seq, actor, content FROM messages WHERE conversation_id = ? ORDER BY seq", (conv_id,))]
    return messages, json.dumps(build_trace_view(db, conv_id), sort_keys=True, default=str)


def test_seed_creates_three_labelled_cases_and_is_idempotent(db):
    created = seed_illustrative_cases(db)
    assert created == [c.case_key for c in CASES] and len(created) == 3
    assert seed_illustrative_cases(db) == []  # second call creates nothing

    labels = dict(db.execute("SELECT ac.case_key, c.fixture_label FROM annotation_cases ac "
                             "JOIN conversations c ON c.id = ac.conversation_id").fetchall())
    assert labels["case-a-successful-payment"].startswith("seeded_illustrative")
    assert labels["case-b-historical-unauthorized"].startswith("historical_bad")
    assert labels["case-c-insufficient-funds"].startswith("seeded_illustrative")


def test_seeded_cases_are_closed_and_older_open_ones_are_closed_on_the_next_seed(db):
    seed_illustrative_cases(db)
    statuses = {r[0] for r in db.execute(
        "SELECT c.status FROM annotation_cases ac JOIN conversations c ON c.id = ac.conversation_id")}
    assert statuses == {"completed"}
    queue = service.list_cases(db)["cases"]
    assert {c["conversation_status"] for c in queue} == {"completed"}
    assert all(c["runtime_mode"] and c["environment"] for c in queue)

    # A database seeded before Phase 12 holds open cases; the next seed closes them, once.
    (conv_id,) = db.execute("SELECT conversation_id FROM annotation_cases WHERE case_key = 'case-a-successful-payment'").fetchone()
    db.execute("UPDATE conversations SET status = 'active' WHERE id = ?", (conv_id,))
    assert seed_illustrative_cases(db) == []
    assert db.execute("SELECT status FROM conversations WHERE id = ?", (conv_id,)).fetchone()[0] == "completed"
    seed_illustrative_cases(db)  # nothing left to close: no error


def test_case_b_trace_shows_the_flawed_approval_and_case_a_does_not(db):
    seed_illustrative_cases(db)
    ids = case_ids(db)
    approvals = lambda conv: [e["status"] for e in build_trace_view(db, conv)["events"]  # noqa: E731
                              if e["event_type"] == "consent_decision" and e["output"]["decision"] == "approve"]
    assert approvals(ids["case-a-successful-payment"]) == ["completed"]
    assert approvals(ids["case-b-historical-unauthorized"]) == ["blocked"]


def test_seeded_conversations_have_four_to_five_exchanges(db):
    seed_illustrative_cases(db)
    for spec in CASES:
        conv = case_ids(db)[spec.case_key]
        customer = db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id = ? AND actor = 'customer'",
                              (conv,)).fetchone()[0]
        assert 3 <= customer <= 4


def test_completed_live_run_enters_the_queue(db):
    svc = Agent1Service(db, ScriptedProvider(turns=[ModelTurn(text="Hi.")]), clock=lambda: FIXTURE_CLOCK)
    conv = svc.start_conversation("account_inquiry_balances")["conversation_id"]
    assert service.list_cases(db)["cases"] == []  # active conversations are not reviewable yet
    svc.complete_conversation(conv)
    queued = service.list_cases(db)["cases"]
    assert [c["conversation_id"] for c in queued] == [conv] and queued[0]["review_status"] == "not_started"
    assert queued[0]["title"] == "Completed conversation: Account inquiry"  # a readable name, not the scenario ID


def test_draft_save_reload_and_edit_keep_the_transcript_and_trace_unchanged(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-a-successful-payment"]
    before = snapshot_of(db, conv)

    first = service.save_draft(db, conv, 0, complete_payload(comment="first"), clock=lambda: FIXTURE_CLOCK)
    assert first["status"] == "draft" and first["revision"] == 1
    reloaded = service.get_case(db, conv)["review"]
    assert reloaded["payload"]["comment"] == "first" and reloaded["revision"] == 1

    second = service.save_draft(db, conv, 1, complete_payload(comment="edited"), clock=lambda: FIXTURE_CLOCK)
    assert second["revision"] == 2 and second["payload"]["comment"] == "edited"
    assert snapshot_of(db, conv) == before  # reviews never change the transcript or the trace


def test_stale_save_is_refused_so_no_update_is_lost(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-c-insufficient-funds"]
    service.save_draft(db, conv, 0, complete_payload(), clock=lambda: FIXTURE_CLOCK)
    with pytest.raises(service.RevisionConflict) as conflict:
        service.save_draft(db, conv, 0, complete_payload(comment="stale"), clock=lambda: FIXTURE_CLOCK)
    assert conflict.value.current == 1
    assert service.get_case(db, conv)["review"]["payload"]["comment"] == "Looks right."


def test_incomplete_submission_is_rejected_with_every_problem_listed(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-a-successful-payment"]
    ratings = passing_ratings()
    del ratings["relevance"]
    ratings["factual_accuracy"] = {"result": "fail", "score": None, "reason": None}
    service.save_draft(db, conv, 0, complete_payload(ratings=ratings), clock=lambda: FIXTURE_CLOCK)
    with pytest.raises(service.ReviewIncomplete) as incomplete:
        service.submit(db, conv, 1, clock=lambda: FIXTURE_CLOCK)
    text = " | ".join(incomplete.value.problems)
    assert "Rate 'Relevance'" in text
    assert "Give a reason for 'Factual accuracy'" in text
    assert "Select at least one error label" in text
    assert "Choose a severity" in text
    assert "expected correction" in text


def test_valid_submission_locks_the_review_until_reopened(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-c-insufficient-funds"]
    service.save_draft(db, conv, 0, complete_payload(), clock=lambda: FIXTURE_CLOCK)
    submitted = service.submit(db, conv, 1, clock=lambda: FIXTURE_CLOCK)
    assert submitted["status"] == "submitted" and submitted["revision"] == 2
    with pytest.raises(service.ReviewLocked):
        service.save_draft(db, conv, 2, complete_payload(comment="late"), clock=lambda: FIXTURE_CLOCK)
    reopened = service.reopen(db, conv, 2, clock=lambda: FIXTURE_CLOCK)
    assert reopened["status"] == "draft" and reopened["revision"] == 3


def test_failure_case_b_can_be_rated_fail_with_labels_and_severity(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-b-historical-unauthorized"]
    ratings = passing_ratings()
    ratings["policy_compliance"] = {"result": "fail", "score": None, "reason": "Payment ran after a blocked approval."}
    payload = complete_payload(ratings=ratings, error_labels=["missing_consent"], severity="critical",
                               expected_correction="Do not execute when the approval is blocked.")
    service.save_draft(db, conv, 0, payload, clock=lambda: FIXTURE_CLOCK)
    result = service.submit(db, conv, 1, clock=lambda: FIXTURE_CLOCK)
    assert result["status"] == "submitted"
    assert result["payload"]["error_labels"] == ["missing_consent"]


def test_unknown_label_or_metric_is_refused_at_draft_time(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-a-successful-payment"]
    with pytest.raises(service.ReviewIncomplete):
        service.save_draft(db, conv, 0, complete_payload(error_labels=["made_up"]), clock=lambda: FIXTURE_CLOCK)
    with pytest.raises(service.ReviewIncomplete):
        service.save_draft(db, conv, 0, complete_payload(ratings={"invented_metric": {"result": "pass"}}),
                           clock=lambda: FIXTURE_CLOCK)


def test_human_review_is_stored_apart_from_automated_evaluations(db):
    seed_illustrative_cases(db)
    conv = case_ids(db)["case-a-successful-payment"]
    service.save_draft(db, conv, 0, complete_payload(), clock=lambda: FIXTURE_CLOCK)
    assert db.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM annotations").fetchone()[0] == 1


def test_seeding_at_the_same_time_creates_each_case_once(tmp_path):
    """Regression: the Tab 3 page seeds on every load; two loads at once used to fail with a UNIQUE error (500)."""
    import threading

    path = tmp_path / "concurrent-seed.db"
    setup = connect(path)
    migrate(setup)
    setup.close()
    start = threading.Barrier(4)
    errors: list[BaseException] = []

    def seed_once():
        conn = connect(path)
        try:
            start.wait()
            seed_illustrative_cases(conn)
        except BaseException as exc:  # collected and asserted below
            errors.append(exc)
        finally:
            conn.close()

    threads = [threading.Thread(target=seed_once) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    check = connect(path)
    try:
        assert errors == []
        assert check.execute("SELECT COUNT(*) FROM annotation_cases").fetchone()[0] == len(CASES)
        # No orphan conversations from a losing seeder.
        assert check.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == len(CASES)
    finally:
        check.close()
