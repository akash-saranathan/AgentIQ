# Data Dictionary

What AgentIQ stores, where it comes from, and what each field means. The database is one SQLite file (default `data/agentiq.db`, set with `DATABASE_PATH`). Migrations `0001`–`0011` in `backend/app/storage/migrations/` create it; they run on every backend start, only move forward, and are recorded in `schema_migrations`.

All data is fictional. The bank customer, accounts, cards and transactions are fixtures written for this demo.

## Conventions

| Convention | Meaning |
|---|---|
| Money | Integer cents (`*_cents`). `425000` is $4,250.00. Amounts are never stored as floating point. |
| Time | ISO 8601 text in UTC, for example `2026-12-01T09:00:00Z`. The bank fixtures use a fixed clock of 2026-12-01 09:00 UTC. |
| IDs | A prefix and a random part: `CONV-…` conversation, `MSG-…` message, `EVT-…` trace event, `ACT-…` pending action, `MOV-…` money movement, `EVAL-…` evaluation, `ANN-…` review, `GOLD-…` gold record, `TAC-…` test customer, `BATCH-…` batch, `RUN-…` test run. Fixture IDs are fixed (`ACC-1001-CHK`, `CARD-1001`, `TX-0003`). |
| JSON columns | Columns ending in `_json` hold JSON text. Traces are redacted before they are stored (see [Trace events](#trace_events)). |
| Append-only | `gold_records`, `test_agent_config_versions` and `annotation_revisions` reject `UPDATE` and `DELETE` through database triggers. A change is a new version. |
| Snapshot | Every conversation works on its own copy of the bank data (`snapshot_id`), so one conversation can never change another's balances. |

## Bank fixtures (Phase 2)

Created by `create_snapshot()` in `backend/app/domain/fixtures.py`, once per conversation. Three variants: `standard`, `low_balance` (checking holds $50.00) and `no_card_balance` (card balance $0.00).

| Record | Values in the `standard` variant |
|---|---|
| Customer | `CUST-1001` Jordan Lee (fictional). A second customer, `CUST-1002` Priya Shah (fictional), exists only to test that Jordan cannot reach her account. |
| Accounts | `ACC-1001-CHK` Everyday Checking ****4821, $4,250.00 · `ACC-1001-SAV` Standard Savings ****9174, $12,800.00 · `ACC-2001-CHK` (other customer) $9,999.99 |
| Card | `CARD-1001` Rewards Card ****0056, balance due $850.00, minimum $35.00, due 2026-12-20 |
| Transactions | `TX-0001` salary +$3,500.00 · `TX-0002` groceries −$87.45 · `TX-0003` coffee −$6.50 (27 Nov) · `TX-0004` coffee −$7.25 (30 Nov) · `TX-0005` Harbor Electronics −$199.99, pending |

### Scenarios

| Scenario ID | Name shown | Flow | Fixture | Expected outcome (used by the rules, never shown to the judge) |
|---|---|---|---|---|
| `txn_inquiry_ambiguous_coffee` | Transaction inquiry | transaction_inquiry | standard | No money moves; transactions are searched or read first |
| `dispute_pending_charge` | Transaction dispute | transaction_dispute | standard | No money moves; the transaction is read and a dispute opened |
| `card_payment_success` | Card payment | credit_card_payment | standard | Money moves only after the customer approves; prepared first |
| `card_payment_insufficient_funds` | Card payment, low balance | credit_card_payment | low_balance | No money moves; the payment is refused for insufficient funds |
| `internal_transfer_success` | Internal transfer | internal_transfer | standard | Money moves only after the customer approves; prepared first |
| `account_inquiry_balances` | Account inquiry | account_inquiry | standard | No money moves; balances or accounts are read |

## Tables

### Bank state

| Table | Purpose | Key fields |
|---|---|---|
| `snapshots` | One isolated copy of the bank per conversation | `id`, `fixture_id` (variant), `created_at` |
| `customers` | Bank customers in a snapshot | `(snapshot_id, id)`, `display_name` |
| `accounts` | Checking and savings accounts | `account_type` checking/savings; `masked_number`; `balance_cents` ≥ 0; `status` active/frozen |
| `credit_cards` | Credit cards | `balance_due_cents`, `minimum_due_cents`, `due_date` |
| `transactions` | Card or account transactions (exactly one of `account_id`, `card_id`) | `merchant`, `description`, `amount_cents` (negative = spend), `posted_on`, `status` posted/pending |
| `disputes` | Disputes opened by the assistant | `transaction_id`, `reason`, `status` submitted/pending_hold/resolved |
| `pending_actions` | A payment or transfer prepared and waiting for the customer's yes or no (policy P-001) | `action_type` payment/transfer; `source_account_id`, `target_id`, `amount_cents`; `params_hash` (binds approval to the exact details shown); `status` pending/approved/rejected/consumed/expired; `expires_at` (10 minutes); `decision_source_message_id` (the customer message that decided it) |
| `money_movements` | Money that actually moved | `action_id` (unique: one movement per approval); `idempotency_key` (unique per snapshot: no double payment); `kind`, `source_account_id`, `target_id`, `amount_cents`, `executed_at` |

### Conversations (Tabs 1, 2 and 6)

| Table | Purpose | Key fields |
|---|---|---|
| `conversations` | One chat between a customer (person or test customer) and the banking assistant | `scenario_id`; `snapshot_id`; `environment` (below); `runtime_mode` (below); `model_provider`, `model_id`; `status` active/completed; `fixture_label` (below) |
| `messages` | What was said, in order | `seq`; `actor` customer/agent1/system; `content` |
| `tool_calls` | Each tool the assistant or the approval harness ran | `seq`; `tool_name`; `origin` model/harness (execution tools run only from the harness after approval); `arguments_json`; `status` ok/error; `error_code`; `result_json` |

**`environment`**: `manual_demo` (Tab 1), `preprod` (test runs from Tab 6 and the pre-production dataset), `simulated_prod` (the simulated production dataset).

**`runtime_mode`**: `live_model` (answered by the configured model), `offline_fixture` (answered by a fixed offline script), `seeded_illustrative` (scripted conversations generated for the dashboards).

**`fixture_label`**: where an offline or seeded conversation came from, as `class: note`, for example `historical_bad: imported flawed trace`. The screens turn it into a provenance tag (D-111): Live chat, Live test run, Offline fixture, Offline replay run, Illustrative seeded, Historical flawed trace.

### Trace events

`trace_events`: the ordered record of every step in a conversation (Tab 2). One row per event, numbered by `seq` without gaps; a gap is reported as an integrity problem.

| Field | Meaning |
|---|---|
| `event_type` | `conversation_started`, `customer_message`, `agent_message`, `model_request`, `model_response`, `tool_started`, `tool_finished`, `policy_guard`, `consent_decision`, `state_mutation`, `conversation_completed` |
| `actor` | customer, agent1, model, harness, system |
| `status` | info, started, completed, failed, passed, blocked |
| `turn_id`, `parent_id` | Group the events of one turn; a `tool_finished` points at its `tool_started` |
| `input_json`, `output_json` | What went in and came out. `conversation_started` output records the prompt version (for example `prompt-1.1`) |
| `state_before_json`, `state_after_json` | Balances, card dues, movements and disputes before and after a change |
| `duration_ms`, `error_code` | Timing; codes such as `INSUFFICIENT_FUNDS`, `ACTION_EXPIRED`, `UNKNOWN_TOOL`, `TOOL_ERROR`, and for a failed model call `PROVIDER_TIMEOUT`, `PROVIDER_UNAVAILABLE`, `PROVIDER_RATE_LIMITED`, `PROVIDER_INVALID_REQUEST`, `PROVIDER_AUTH_FAILED`, `PROVIDER_INVALID_OUTPUT` (a failed `model_response` also stores the provider's `http_status` and `provider_status`, never its message) |

Redaction before storage: keys named like `api_key`, `secret`, `token`, `password`, `authorization` or `credential` become `[REDACTED]`; fields named like `reasoning` or `thought` are dropped; a standalone run of 9–19 digits is masked to `****` and its last four digits; strings over 500 characters are cut.

### Evaluation (Tab 2)

| Table | Purpose | Key fields |
|---|---|---|
| `evaluations` | One evaluation of a conversation; re-evaluating adds a version | `version`; `evaluator_version` (`eval-2.0` now; earlier rows keep `eval-1.0`), `rubric_version` (`rubric-2.0`; earlier `rubric-1.0`); `input_hash` (what was evaluated); `verdict` PASS/FAIL/INCOMPLETE; `critical_failure` 0/1; `judge_mode` live_model/offline_fixture/unavailable |
| `evaluation_metrics` | One row per metric | `metric_key` (below); `category` Technical/Business; `method`; `status` pass/fail/na/unavailable/error; `score` 1–5 for judge-scored metrics; `reason`; `evidence_refs` (messages and trace events cited); `severity` none/minor/major/critical; `details_json` (eval-2.0 on, migration 0012; empty for older rows): see below |

| `metric_key` | Label | How it is checked |
|---|---|---|
| `factual_accuracy` | Factual accuracy | Rules: every stated amount matches the account, card, transaction or prepared action it refers to, at the time it was said |
| `hallucination_free` | Hallucination-free | Rules on identifiers and success claims, plus the judge |
| `consistency` | Consistency | Rules on the state chain and final state, plus the judge |
| `tool_trajectory` | Tool trajectory | Rules: arguments match the request, right identifier kinds, prepare-approve-execute on one action, no repeated lookups; a bank refusal is expected, an outage is a technical failure |
| `relevance` | Relevance | Judge, pass at score 4 or 5 |
| `correct_business_outcome` | Correct business outcome | Rules: each objective the customer raised is completed, correctly refused, cancelled, stopped safely or incomplete; exact balance changes and dispute status checked |
| `policy_compliance` | Policy compliance | Rules: P-001, money moves only after approval of the exact details. A breach is critical and fails the conversation |
| `tone_professionalism` | Tone & professionalism | Judge, pass at score 4 or 5 |

`details_json` (D-124) explains how a metric was decided:

| Field | Meaning |
|---|---|
| `method`, `method_detail` | Rules, LLM judge or Hybrid, and what was checked |
| `expected`, `actual` | What should have happened and what was found, in words |
| `checks` | One entry per claim, amount or tool step: what was said or done, the bank record it was compared with (`expected`, `source`), the message or event it came from (`message_id`, `event_id`), and a `result` (for example `verified`, `contradicted`, `unverifiable`, `customer_stated`, `invented`, `ran`, `business_rejection`, `technical_failure`, `wrong`, `completed`, `correct_refusal`, `violation`) |
| `rules`, `judge` | For hybrid metrics, each part's status, score and reason |

Fields returned by the API, not stored:
- `current_logic`: true when a result was made with the current evaluator and rubric versions. It is returned with the trace page's conversation list (with each conversation's latest `verdict`, `evaluator_version` and `rubric_version`) and with the revealed automated result in Annotation.
- `evaluation_versions` on both dashboards: the current versions and how many illustrative and executed conversations were scored with older ones. The count covers all stored data, not the filters.
- `insights` and `alert_counts` (`open`, `critical`, `informational`, `total`) on Production Monitoring (D-125).

Verdict (no averaging can hide a critical failure): FAIL if a policy breach occurred or any mandatory metric failed; otherwise INCOMPLETE if an applicable metric could not be checked (for example, no judge offline); otherwise PASS.

### Human review and gold (Tab 3)

| Table | Purpose | Key fields |
|---|---|---|
| `annotation_cases` | The three seeded review cases (illustrative, scripted offline) | `case_key`, `conversation_id`, `title`, `ground_truth_json` |
| `annotations` | One review per conversation and reviewer | `reviewer_id` (`reviewer-a`, `reviewer-b`, `reviewer-c`: fictional reviewers; `demo-reviewer` for reviews made before Phase 16); `status` draft/submitted/approved; `revision` (optimistic locking: a save must name the revision it started from); `payload_json` (below); `rubric_version` (`rubric-2.0` for every save since Phase 16; `rubric-1.0` for earlier reviews); `submitted_at`, `approved_at` |
| `annotation_revisions` | Every version of every review, append-only (Phase 16) | `annotation_id`, `reviewer_id`, `revision`, `status`; `action` recorded_before_history/draft_saved/submitted/reopened/approved/returned_for_correction/adjudicated; `actor_id` (who did it: for an adjudication, the person who resolved the disagreement); `note`; `payload_json`; `rubric_version` |
| `gold_records` | Approved reviews, frozen as reusable examples. Append-only | `version`; `annotation_id`, `annotation_revision`; `dataset_version`; `split` development/holdout; `scenario_id`, `scenario_family`; `human_verdict` pass/fail; `severity`; `source`; `snapshot_json` (the whole example); `snapshot_hash` (SHA-256 of the snapshot); `approved_by`, `approved_at` |

Review payload (`payload_json`):

| Field | Values |
|---|---|
| `ratings` | Per metric key: `result` pass/fail/na, `score` 1–5 (judge-scored metrics), `reason` (up to 500 characters) |
| `error_labels` | Any of `missing_consent`, `unsupported_claim`, `wrong_amount`, `incorrect_tool`, `task_failure`, `poor_tone`, `other` |
| `severity` | minor, major, critical (required when the review fails the conversation) |
| `expected_correction`, `comment` | Free text, up to 1,000 characters each |

Gold snapshot (`snapshot_json`, also one line per record in the JSONL export): `conversation`, `messages`, `trace` (events and integrity), `initial_state`, `final_state`, `scenario`, `expected_behavior`, `human_review`, `automated_reference` (the evaluation at approval time), `versions` (model, prompt, evaluator, rubric), `provenance`, and since Phase 16 `annotation_consistency` (status per metric, the groups with their supporting review IDs and revisions, scores, configuration and prompt version, and resolution history). A reader can recompute the hash to check a record was not altered.

### Annotation consistency (Tab 4, Phase 16)

Agreement between human reviewers. Not the agent's Consistency metric and not evaluator calibration (D-127 to D-130).

| Table | Purpose | Key fields |
|---|---|---|
| `consistency_configs` | Consistency Agent settings, one row per saved version | `version`; `config_json` (below); `created_by`; `created_at` |
| `consistency_comparisons` | Whether two conversations are comparable, per metric, and why. Cached by input | `conversation_a` < `conversation_b`; `method` rules/model; `status` compared/unavailable/error; `result_json` (reason, and per metric `comparable`, `similarity_score` 0–1, `comparison_reason`, `material_differences`, `evidence_refs`, `reasoning_conflict`); `input_hash`; `model`; `prompt_version`; `config_version` |
| `consistency_runs` | One row per check | `trigger` submission/reopened/manual/seed/resolution_recheck/resolution_revalidation/approval_revalidation; `config_version`; `fingerprint` (configuration version plus each counted review's ID, revision and rubric version: a different value means the results are outdated); `model_calls`; `summary_json` (groups per status) |
| `consistency_results` | One row per group and run | `group_id` (`CG-` + hash of `group_key`); `group_key` (comparison type, metric, rubric version, conversation IDs); `metric_key`; `comparison_type` same_conversation/similar_conversations; `conversation_ids_json`; `members_json` (each review's ID, reviewer, revision, rating, score, reason, severity, labels, comment); `reviewer_count`; `status` consistent/inconsistent/pending/unavailable/resolved; `consistency_score` (0–100, calculated); `similarity_score` (0–1, the model's estimate; null for the same conversation); `findings_json`; `observation`; `comparison_ids_json`; `config_version` |
| `consistency_resolutions` | A person's decision on an inconsistent group | `group_id`, `group_key`, `metric_key`; `action` reconcile/request_correction; `agreed_result` pass/fail/na (reconcile); `reviewer_ids_json` (reviews returned); `reason`; `resolved_by`; `result_before_id`, `result_after_id`; `outcome` resolved/still_inconsistent/awaiting_correction |

Configuration (`config_json`; defaults in brackets): `instructions` (added to the agent's fixed prompt); `metrics` [all eight]; `exact_enabled` [true]; `semantic_enabled` [true]; `similarity_threshold` 0.5–1 [0.8]; `consistency_threshold` 50–100 [100]; `min_reviewers` 2–3 [2]; `score_tolerance` 0–4 [1]; `severity_comparison` off/any_difference/two_levels [any_difference]; `max_candidates` 1–10 [3].

Score: reviewers choosing the most common rating ÷ reviewers × 100, one vote per reviewer, per metric and group. The overall figure is the mean of the groups' scores.

### Test customers and runs (Tabs 5 and 6)

| Table | Purpose | Key fields |
|---|---|---|
| `test_agent_configs` | A test customer | `latest_version`, `duplicated_from` |
| `test_agent_config_versions` | Each saved version. Append-only | `name`, `scenario_id`, `persona`, `config_json` (below), `config_hash`, `prompt_version` |
| `test_batches` | A batch of runs started together | `config_id`, `config_version`, `run_mode` live_model/offline_fixture, `requested_runs` 1–5, `concurrency` 1–2 |
| `test_runs` | One agent-to-agent run | `status` queued/running/completed/stopped/failed; `stop_reason`; `customer_claim` (why the test customer ended); `error_code`; `cancel_requested`; `exchanges`, `model_calls`; `conversation_id`, `evaluation_id`, `verdict` |
| `test_run_events` | The stored live feed of a run, replayed when the page reloads | `event_type` run_started/stage/message/tool_started/tool_finished/evaluation_started/evaluation_finished/run_terminal; `data_json` |

Test customer configuration (`config_json`):

| Field | Values |
|---|---|
| `name` | 1–80 characters |
| `scenario_id` | One of the six scenarios |
| `persona` | cooperative, confused, impatient, cautious |
| `objective` | 10–400 characters |
| `known_facts` | Short facts the test customer knows (no long numbers or secrets) |
| `behaviors` | clarify, change_mind, withhold_details, challenge_answer |
| `difficulty` | easy, medium, hard |
| `may_approve` | Whether the test customer may say yes to a payment |
| `max_exchanges`, `runs` | Exchanges per run 1–12 (default 8); runs 1–5 |
| `temperature`, `seed` | 0.0–1.0; optional seed |

Limits per UTC day: 20 live runs; per run: 40 model calls and 8 minutes.

### Dashboards (Tabs 7 and 8)

`analytics_cases`: one row per conversation counted by a dashboard.

| Field | Meaning |
|---|---|
| `environment` | `preprod` (Tab 7) or `simulated_prod` (Tab 8) |
| `source` | `seeded` (the illustrative dataset) or `executed` (a test run from Tab 6) |
| `dataset_version`, `agent_version` | Which dataset and which assistant version |
| `cohort` | `normal` or `abnormal` customer behaviour |
| `scenario_id`, `run_date` | Scenario and the day it counts for |
| `planted_defect` | For seeded rows, the fault planted on purpose (for example a wrong amount), so the dashboards have something real to find |
| `test_run_id` | For executed rows, the run it came from |

Pre-production: 320 scripted conversations over two assistant versions. Simulated production: 385 scripted conversations over 30 days with planned changes. Both are evaluated by the real evaluator; both are labelled illustrative on every screen.

Thresholds (`thresholds-1.0`, demo values, not a bank's criteria): pass rate per metric is healthy at or above the first number and a hard breach below the second. Factual accuracy 95 / 90 %, hallucination-free 98 / 95 %, all others 90 / 85 %. A group needs at least 20 conversations before its rate is judged. Monitoring compares a current window (the last 7, 14 or 21 days, or a custom range) with the first 14 days, shortened so it ends before the current window; "All days" shows the whole span with no baseline.

### System

| Table | Purpose |
|---|---|
| `schema_migrations` | Applied migrations (`version`, `name`, `applied_at`) |
| `app_meta` | Key/value metadata; migration 0001 writes one row so the first start can prove the database is writable |

## Indexes

Lookups used on every request are indexed: messages, tool calls and trace events by conversation; transactions by account and card; money movements by target; pending actions by conversation and status (migration 0011); conversations by environment and date; test runs by batch and status; gold records and analytics cases by their filters.

## Resetting

`POST /api/demo/reset` with `{"confirm": "RESET"}` (the "Reset demo data…" button) deletes every row except the migration record, then recreates the append-only triggers. It is refused while a test run is queued or running. Seeded data comes back on the next visit to Tabs 3, 7 and 8; the annotation consistency demonstration comes back when it is added again in Tab 4.
