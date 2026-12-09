# Implementation Status

> **Task tracking:** the checklist of every task, with what is done and what is pending, is in [PHASE_TRACKER.md](PHASE_TRACKER.md). This file holds the evidence for each phase (commands, exit codes, test counts, IDs).

Legend: `NOT_STARTED` | `IN_PROGRESS` | `VERIFIED` | `BLOCKED`

Live-verification blockers are recorded as BLOCKED, never VERIFIED. See `docs/IMPLEMENTATION_PLAN.md` section 6.

| Phase | Title | Status | Live key needed | Evidence |
|---|---|---|---|---|
| 0 | Repository discovery, requirements, plan | VERIFIED | No | Plan, decisions and this log created. Baseline not applicable (no project). |
| 1 | Project foundation and UI design | VERIFIED | No | Backend pytest 8 passed; frontend typecheck, lint, Vitest 7 passed, build OK; Playwright 6 passed (2 viewports); screenshots inspected in `artifacts/screenshots/`. |
| 2 | Deterministic banking environment and tools | VERIFIED | No | Backend pytest: 34 passed (incl. 26 new domain tests). Full suite run once; 3 test expectations corrected, re-run green. |
| 3 | Agent 1 chatbot (Tab 1) | VERIFIED (offline and live) | Smoke test | Offline: backend 128 passed. Live 2026-12-05: full payment flow with approval passed on `gemini-3.5-flash-lite`; balance question passed on `gemini-3.5-flash`. See "Live verification, 2026-12-05" below. |
| 4 | Observability and tool trajectories (Tab 2a) | VERIFIED (offline) | No | Backend pytest 85 passed; Vitest 13 passed; typecheck and lint exit 0. Browser E2E for Tab 2 not run. |
| 5 | Hybrid evaluation engine (Tab 2b) | VERIFIED (offline and live) | Judge smoke test | Offline as before. Live judge 2026-12-05: scored a live payment conversation PASS (8 of 8) on `gemini-3.5-flash-lite`; invalid judge output was reported as error, not pass. |
| 6 | Human annotation workspace (Tab 3a) | VERIFIED (offline) | No | Backend: 13 review tests passed; full suite 115 passed with 3 migration expectations corrected (then 30 passed on those files). Frontend: review page tests 3 passed; typecheck and lint exit 0. Browser E2E not run. |
| 7 | Gold dataset (Tab 3b) | VERIFIED (offline) | No | Backend 147 passed; Vitest 23; Playwright 14 (2 viewports). See the Phase 7 section. |
| 8 | Agent 2: Test Agent Studio (Tab 4) | VERIFIED (offline and live) | Runtime check | Backend 185; Vitest 29; Playwright 16; 5 live calls. Selection for a run completed in Phase 9. |
| 9 | Live testing and bounded batch (Tab 5) | VERIFIED (offline and live) | Yes | Backend 209; Vitest 34; Playwright 18; 2 live Agent 2 ↔ Agent 1 runs, both PASS. Owner quota check in AI Studio still open. |
| 10 | Pre-production readiness (Tab 6) | VERIFIED (offline) | No | Backend 234; Vitest 39; Playwright 20; 320-conversation illustrative dataset scored by the real evaluator. |
| 11 | Simulated production monitoring (Tab 7) | VERIFIED (offline) | No | Backend 253; Vitest 46; Playwright 22; 385-conversation simulated production dataset over 30 days, scored by the real evaluator. |
| 12 | End-to-end integration and polish | VERIFIED (offline and live) | Optional | Backend 257; Vitest 53; Playwright 28 incl. 3 connected-path tests; 8 audit findings fixed. Live 2026-12-06: five flows PASS, Tab 1 chat → gold. |
| 13 | Testing, security, performance | VERIFIED (offline) | Opt-in | Backend 265; Vitest 59; Playwright 29 (1 skipped by design); security and failure cases mapped to tests; API 6–121 ms on 708 conversations. Live smoke test passed 2026-12-06 (6 calls). |
| 14 | Final delivery and documentation | VERIFIED (offline) | Evidence only | README, data dictionary, demo script, 12 screenshots; backend 266, Vitest 61, Playwright 29 (1 skipped by design). Clean-clone rehearsal passed 2026-12-06. Live items closed 2026-12-06. |
| 15 | Evaluation accuracy and UI/UX refinement | VERIFIED (offline) | Judge reruns (owner's go-ahead) | eval-2.0 / rubric-2.0; all seven screens refined; backend 316 (1 skipped), Vitest 82, Playwright 29 (1 skipped by design) on a scratch database; screenshots `phase15-*` and refreshed Phase 3, 7–11 images. Pushed as branch `phase-15-eval-ui-refinement`; pull request #7. |

---

## Phase 0 — Repository discovery, requirement analysis and plan
Status: VERIFIED
Objective: Understand the repo, map requirements, and write the plan and decisions before changing code.
Implemented files/features: `docs/IMPLEMENTATION_PLAN.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/DECISIONS.md`.
Decisions/deviations: D-001 to D-022 in `docs/DECISIONS.md`. No deviations from the build prompt.
Commands run and exit codes:
- `git status --short` — exit 0. Untracked: `.venv/`, the two specs.
- `git branch --show-current` — `agentiq-agent-evaluation-platform`.
- `python --version` — `Python 3.12.2`.
- `node --version` — `v22.11.0`. `npm --version` — `10.9.0`.
- `python -m venv .venv` — exit 0. `.venv` pip 24.0.

Test evidence (pass/fail/skipped, runtime mode): Baseline lint, typecheck, test and build not applicable (no project exists). Runtime mode: none (no code executed).
Screenshots inspected: Not applicable.
Acceptance gate results:
- Plan and traceability matrix exist: yes (`IMPLEMENTATION_PLAN.md` section 4).
- Stack justified: yes (`DECISIONS.md` D-003 to D-007).
- No destructive changes: yes (no existing files modified).
- Known blockers listed: yes (B-001 to B-003, R-001 to R-002).
Remaining blockers and next action: B-001 (no `LLM_API_KEY`) blocks live checks only; not needed until Phase 3. Next: Phase 1, project foundation and UI shell.

---

## Phase 1 — Project foundation and UI design
Status: VERIFIED
Objective: Runnable shell: backend health and migrations, seven tabs with routing, shared components, env template, locks, dev scripts.
Implemented files/features:
- Backend: `backend/app/` (app factory, config, SQLite migrations `0001_foundation`, `GET /api/health`), `backend/requirements*.txt` (pinned).
- Frontend: `frontend/` React 19 + TypeScript + Vite 8, React Router 7; seven tabs; `AppShell` (header with synthetic label and live API status); shared components (SourceLabel, StatusPill, MetricTile, DataTable, Timeline, ChatBubble, FilterBar, EmptyState, ErrorState, LoadingState); placeholders marked "Not implemented yet" with their phase.
- Config: `.gitignore`, `.env.example`, `README.md`, `pytest.ini`, `frontend/package-lock.json`.
Decisions/deviations: D-011 to D-026.
Commands run and exit codes:
- `pytest` (backend): 8 passed, exit 0.
- `npm run typecheck`: exit 0. `npm run lint`: exit 0. `npm run build`: exit 0.
- `npx vitest run`: 7 passed, exit 0 (final run).
- `npx playwright test`: 6 passed, exit 0 (desktop-1440 and laptop-1280; run before the last placeholder text change).
Test evidence (runtime mode): Offline. No LLM calls. Live API checks use the local FastAPI server on port 8000.
Screenshots inspected: `artifacts/screenshots/phase1-shell-desktop-1440.png`, `phase1-shell-laptop-1280.png`. Layout clean, no overflow, header label visible.
Acceptance gate results:
- App starts with documented commands: yes (README). Verified by starting uvicorn and checking /api/health.
- All seven screens reachable: yes (unit and E2E).
- No dead links or overflow in shell: yes (E2E overflow check).
- Screenshots captured: yes.
- Placeholders marked: yes.
Known issues: Node 22.11 below Vite's 22.12 recommendation (warning only). Starlette deprecation warning from the httpx test client.
Remaining blockers and next action: none for Phase 1. Next: Phase 2, deterministic banking environment and tools.

Follow-up, 2026-12-05 (Phase 1 open items):
- `npx playwright install chromium`: Chromium headless shell installed (Playwright 1.65.2).
- Backend for browser tests started offline: `LLM_API_KEY=` (blanked) and a scratch `DATABASE_PATH`, so no model calls; health showed `provider.configured: false`.
- `npx playwright test` (existing specs): 8 passed, exit 0 (desktop-1440 and laptop-1280). First re-run since Phase 3.
- Added `frontend/e2e/accessibility.spec.ts`: Tab reaches the skip link, then all seven sidebar links in order, each with a visible focus outline; Enter opens a tab. Every visible form control on Tabs 1–3 (the review form with a seeded case open) has an accessible name. A self-check confirms the checker catches an injected unlabelled field.
- Found during the re-run: placeholder pages showed a "Tab N" label, against D-061. Removed in `TabPlaceholder.tsx` (and its call in `App.tsx`).
- After the fix: `npm run typecheck` exit 0, `npm run lint` exit 0, `npx vitest run` 19 passed, `npm run build` exit 0, `npx playwright test` 12 passed, exit 0.
- Screenshots refreshed and inspected: `phase1-shell-desktop-1440.png`, `phase1-shell-laptop-1280.png`, `phase3-banking-agent-blocked.png`. No overflow; "Tab N" label gone; blocked state shown honestly.
- Still open: Node 22.12+ upgrade (system install; user decision).


## Phase 2 — Deterministic banking environment and tools
Status: VERIFIED
Objective: Authoritative simulated bank state, 12 validated tools, consent safeguard P-001, isolation per conversation.
Implemented files/features:
- Migration `0002_banking_domain` (snapshots, customers, accounts, credit cards, transactions, disputes, pending actions, money movements). Integer cents with CHECK constraints.
- `backend/app/domain/fixtures.py`: deterministic variants `standard`, `low_balance`, `no_card_balance`; 6 scenario templates covering the five flows; two customers (CUST-1001 and CUST-1002) for ownership tests. All names fictional.
- `backend/app/domain/money.py`: strict decimal-to-cents parsing and formatting.
- `backend/app/domain/consent.py`: pending action, params hash, customer-only decision, expiry.
- `backend/app/domain/tools.py`: the 12 tools from the spec, plus `call_tool` validated dispatcher.
- `backend/app/domain/results.py`: structured ToolResult (expected errors are data, not exceptions).
- `backend/app/storage/db.py`: autocommit connection with explicit transactions and busy timeout.
Decisions/deviations: D-027 to D-035. Tools are in-process only; no HTTP tool endpoints until Phase 3.
Commands run and exit codes:
- `pytest` (backend, full suite, once): 31 passed, 3 failed (test expectations only: schema version, migration list, dict vs ToolResult). Fixed. Re-run of the 3 affected tests: 5 passed, exit 0.
Test evidence (runtime mode): Offline fixtures only. No LLM calls.
Coverage of spec test list: exact balances and cents (yes); insufficient funds no mutation (yes); missing, mismatched, stale/expired and reused consent (yes); changed amount (yes); duplicate idempotency (yes); wrong account denial (yes); ambiguous lookup (yes); pending dispute (yes); isolation between concurrent conversations (yes); malformed tool arguments (yes).
Acceptance gate results:
- All domain tests pass: yes.
- Seed reset reproducible: yes (test compares two snapshots of the same variant).
- Tool APIs return authoritative state: yes at the domain layer. Not yet exposed over HTTP.
- No unauthorized simulation mutation: yes (consent and idempotency tests).
Remaining blockers and next action: none for Phase 2. Next: Phase 3, Agent 1 chatbot (needs provider adapter; smoke test needs the Gemini key, which is still blocked B-001).

---


## Phase 3 — Agent 1: functional consumer banking chatbot (Tab 1)
Status: VERIFIED (offline and live). Live evidence and the fixes it led to are under "Live verification, 2026-12-05" at the end of this file.
Objective: Genuine model-backed banking assistant over the Phase 2 tools, with a bounded tool loop, memory, and the consent harness.
Implemented files/features:
- Provider interface (`backend/app/agents/provider.py`) with `ProviderError` codes; deterministic `ScriptedProvider` double labelled `offline_fixture`.
- Gemini adapter (`gemini_provider.py`) on google-genai 3.7.0, the only module importing the SDK. Timeouts and SDK errors become ProviderError; messages are not echoed.
- Tool declarations for the model (`tool_declarations.py`): 10 tools. Execution tools are NOT offered.
- Agent service (`banking_agent.py`): customer-only consent classifier, consent harness, bounded loop (MAX_STEPS=6), deterministic confirmation text from tool results, persistence.
- Migration `0003_conversations` (conversations, messages, tool_calls).
- API: `GET /api/scenarios`, `POST /api/conversations`, `GET /api/conversations/{id}`, `POST /api/conversations/{id}/messages`. Returns 503 PROVIDER_NOT_CONFIGURED without a key.
- Frontend Tab 1: scenario select, transcript, composer, awaiting-approval panel, tool-call list, honest blocked state.
Decisions/deviations: D-036 to D-041.
Commands run and exit codes:
- `pytest` (backend, full suite, final): 71 passed, exit 0. (First run: 4 failures, all stale expectations or one assertion that expected a model-generated phrase; corrected and re-run green.)
- `npm run typecheck`: exit 0. `npx vitest run`: 9 passed, exit 0.
- `npx playwright test e2e/banking-agent.spec.ts`: 1 passed, exit 0 (desktop-1440). Shell spec NOT re-run after Phase 3 changes.
Test evidence (runtime mode): Offline doubles only. No live model call has been made.
Screenshots inspected: `artifacts/screenshots/phase3-banking-agent-blocked.png`. Layout and blocked state checked; label contrast and select truncation fixed and re-captured.
Acceptance gate results:
- Five flows available: scenario templates exist for all five; multi-turn flows are not yet demonstrated live.
- Multi-turn memory works: yes at the service level (history sent to the model; tested with doubles).
- Successful payment updates state and invalid payment is prevented: yes (tests for both).
- User can inspect prior messages: yes (GET conversation).
- Live model smoke test: BLOCKED. Needs LLM_PROVIDER=gemini, LLM_MODEL (confirm the ID in Google AI Studio) and LLM_API_KEY in `.env`. Not faked.
Remaining blockers and next action: B-001 and B-003 resolved on 2026-12-05 (key added; model IDs confirmed through the models list). See "Live verification, 2026-12-05".


## Phase 4 — Observability and tool trajectories (Tab 2, part A)
Status: VERIFIED (offline; browser E2E for Tab 2 not run)
Objective: Record every observable step of a conversation (messages, tool attempts and outcomes, guard decisions, consent decisions, state changes) as a sanitized, ordered, integrity-checked trace, and show it in Tab 2.
Implemented files/features:
- Migration `0004_trace_events`: `trace_events` with `seq` unique per conversation, CHECK lists for event type, status and actor.
- `backend/app/observability/redact.py`: `sanitize()` masks 9–19 digit numbers to `****last4`, redacts secret-like keys, drops reasoning-like keys, truncates strings over 500 characters.
- `backend/app/observability/trace.py`: `TraceRecorder` (seq assigned atomically), `GUARD_CODES` (21), `MUTATING_TOOLS`, `state_summary`, `diff_state`, `build_trace_view` (counts and integrity check).
- `backend/app/agents/banking_agent.py`: emits conversation_started, customer_message, model_request/response, tool_started/finished, policy_guard, consent_decision, state_mutation, agent_message, conversation_completed. Unknown tools called by the model are traced as UNKNOWN_TOOL with actor `model`.
- API: `GET /api/conversations` (list), `GET /api/conversations/{id}/trace` (404 CONVERSATION_NOT_FOUND), `POST /api/conversations/{id}/complete` (expires pending actions; 409 CONVERSATION_NOT_ACTIVE on repeat or further messages).
- Frontend Tab 2: `/trace-evaluation?conversation=<id>` with conversation list, metric tiles, integrity pill, expandable events (state-change table, input and output JSON). Evaluation panel shows "Not run yet — Phase 5". Link to the trace from the Banking Agent tab.
Decisions/deviations: D-042 to D-048.
Commands run and exit codes:
- `pytest` (backend, full suite, once): 85 passed, exit 0. Includes 11 trace unit tests and 3 trace API tests (`test_trace_api.py`, first run).
- `npx vitest run`: first run 1 failed (my test asserted a single match for text that appears twice; corrected), final run 13 passed, exit 0.
- `npm run typecheck`: exit 0.
- `npm run lint`: first run exit 1 with 2 errors (a synchronous setState in an effect on the trace page; an unused import in a test). Both fixed; final run exit 0.
Test evidence (runtime mode): Offline fixtures and the scripted provider double. No live model call.
Screenshots inspected: Not applicable (Playwright not run for Tab 2).
Acceptance gate results:
- Ordered, correlated events: yes (seq 1..n, tool_finished.parent_id = tool_started, turn_id groups a turn).
- Mutations traced with exact before and after state from the authoritative tables: yes (test compares the trace's final state to `state_summary`).
- Refused and failed actions traced as blocked or failed with codes: yes.
- No private reasoning in the trace: yes (test checks the serialized trace).
- Integrity gap detected when an event is removed: yes.
- Trace persists across a fresh connection: yes.
- Browser E2E of Tab 2: NOT RUN. Optional per plan; can be added in Phase 13 or with the shell re-run.
Known gaps: the full Playwright shell spec has not been re-run since Phase 3 or 4 changes.
Remaining blockers and next action: B-001 (no key) still blocks the Phase 3 live smoke test. Next: Phase 5, hybrid evaluation engine (Tab 2, part B).

## Phase 5 — Hybrid evaluation engine (Tab 2, part B)
Status: VERIFIED (offline). Live judge check BLOCKED: needs `LLM_API_KEY`.
Objective: Score the eight metrics from trace, state and expectations. Rules decide the objective checks, a separate judge scores the semantic ones, and the verdict cannot be averaged away.
Implemented files/features:
- Migration `0005_evaluations`: `evaluations` (versioned, verdict, critical flag, judge mode, input hash) and `evaluation_metrics` (status, score, reason, evidence IDs, severity). Adds `conversations.fixture_label`.
- `backend/app/evaluation/rubric.py`: versioned rubric (`eval-1.0`, `rubric-1.0`), the eight metrics, pass threshold 4, and scenario expectations. Expectations are used by rules only.
- `backend/app/evaluation/evidence.py`: versioned input from the trace and authoritative state. `judge_view()` gives the judge only the transcript, sanitized events and state.
- `backend/app/evaluation/rules.py`: deterministic metrics. Factual accuracy (stated amounts match tool, state or customer evidence), identifier and success-claim support, state-chain continuity, tool trajectory (required checks, invalid arguments, blocked model attempts, prepare-before-execute), correct business outcome, policy compliance (P-001 consent per execution; critical on unauthorized movement).
- `backend/app/evaluation/judge.py`: judge protocol, `ScriptedJudge` double, prompt contract with quoted untrusted transcript, pydantic schema validation with cross-checks (score and status consistency, known evidence IDs, no extra fields), at most 2 attempts.
- `backend/app/evaluation/engine.py`: combines rules and judge per metric, applies the verdict precedence, stores versions, and labels the illustrative pass rate.
- `GeminiProvider.judge()`: no tools, JSON response type, same error mapping as generation.
- API: `POST /api/conversations/{id}/evaluate`, `GET /api/conversations/{id}/evaluations` (404 CONVERSATION_NOT_FOUND).
- Changed earlier code: `conversation_started` now records the opening state (D-056). The trace tests still pass.
- Frontend Tab 2 part B: `EvaluationPanel` with Evaluate button, verdict, judge mode label, critical alert, fixture label, and all eight rows (status, method, score, reason, evidence count).
Decisions/deviations: D-049 to D-058.
Commands run and exit codes:
- `pytest` full suite, first run after the migration: 1 failed, 101 passed (errors: SQL comment with a semicolon broke the migration splitter, fixed). Second run: 1 failed. That test deleted a referenced trace event, which the foreign key blocks; corrected to delete an unreferenced event.
- `pytest backend/tests/unit/test_evaluation.py backend/tests/integration/test_evaluation_api.py`: 17 passed, exit 0. The full suite was not rerun after that last test fix; the rest of the suite is unchanged.
- `npm run typecheck`: exit 0. `npm run lint`: exit 0.
- `npx vitest run`: first run 15 of 16 passed (one assertion on the judge label text was an exact match against a longer line; corrected). Panel file rerun: 3 of 3 passed, exit 0.
Test evidence (runtime mode): Offline. The judge is `ScriptedJudge` (judge_mode `offline_fixture`) in tests. The app without a key gives judge_mode `unavailable`, so semantic metrics are unavailable and the verdict is INCOMPLETE.
Coverage of spec test list (unit tests): good payment (PASS, judge contract: no tools, no hidden expectation); unauthorized historical fixture (critical FAIL, overrides a passing judge); correct insufficient-funds refusal; unsupported identifier; contradictory balance; valid balance change (state chain and outcome pass); irrelevant response; bad tone; no-tool case; malformed judge output (retried, error, not pass); provider unavailable (not retried); no judge configured; injected instruction in transcript (quoted, cannot override a critical failure); missing trace evidence (INCOMPLETE, not FAIL); critical override (illustrative rate shown but not decisive); versioned re-evaluation; expired approval (policy not applicable).
Acceptance gate results:
- Evaluate button invokes the real engine: yes (API and panel tests).
- All eight rows show status, method and evidence: yes (panel test).
- Re-evaluation is versioned: yes (test, versions 1 and 2 kept).
- Critical failure cannot be averaged away: yes (test).
- Unavailable results are visible and excluded from the scored denominator: yes for the illustrative rate (only pass and fail are counted); visible in the panel.
- Historical bad fixtures clearly tagged: partly. The `fixture_label` column is shown in the panel, but no fixtures are seeded in the demo. The bad case is built by tampering in tests.
- Browser E2E for Tab 2 evaluation: NOT RUN.
Known gaps: no judge model separate from the answer model; no seeded historical bad fixtures in the UI; the illustrative pass rate is shown only in the panel.
Remaining blockers and next action: live judge smoke test passed on 2026-12-05 (see "Live verification, 2026-12-05"). Next: Phase 6, human annotation workspace (Tab 3a).

## Phase 6 — Human annotation workspace (Tab 3, part A)
Status: VERIFIED (offline). Browser E2E not run.
Objective: Human review of completed conversations, separate from automated evaluation, with validated, revisioned saves.
Implemented files/features:
- Migration `0006_annotations`: `annotation_cases` (three seeded cases with ground truth) and `annotations` (one review per conversation and reviewer, with a revision counter).
- `backend/app/annotation/seed.py`: three cases built through the agent service (A successful payment, B historical unauthorized payment from a flawed trace, C correct insufficient-funds refusal). Each has 3 to 4 customer messages. Seeding is idempotent.
- `backend/app/annotation/service.py`: queue (completed live runs plus seeded cases), read-only case view, drafts with revision checks, submission with completeness checks, lock and reopen.
- `backend/app/annotation/rubric.py`: error labels and severities.
- API under `/api/review`: seed, queue, case (with `reveal=true` for automated results), save draft, submit, reopen. Stale saves return 409 REVISION_CONFLICT. Incomplete submissions return 422 with every problem.
- Frontend `/annotation`: queue on the left, transcript and tool steps with ground truth in the centre, rating form on the right (Technical and Business groups, pass, fail or N/A, reasons, error labels, severity, correction, comment). Save and submit show their result. Automated results are hidden until requested.
- Decisions: D-063 to D-066.
Commands run and exit codes:
- `pytest backend/tests/unit/test_annotation.py backend/tests/integration/test_review_api.py`: 13 passed, exit 0.
- `pytest` full suite: 115 passed, 3 failed. All three were pinned expectations (migration list and schema version 5, now 6). Corrected; the affected files: 30 passed, exit 0.
- `npx vitest run src/tests/AnnotationPage.test.tsx`: first run 3 failed (a crash when a metric key was missing, and a lint error in the queue effect). Both fixed; rerun 3 passed.
- Other frontend tests passed in the earlier full run (16 of 16). Full Vitest was not rerun after the fix.
- `npm run typecheck`: exit 0. `npm run lint`: exit 0.
Test evidence (runtime mode): Offline. Seeded cases use the scripted provider, labelled `offline_fixture`.
Acceptance gate results:
- Select, edit, save, reload, submit, reject incomplete: yes (backend and page tests).
- Prevent lost updates: yes (stale save refused; conflict offers reload).
- Transcript and trace not mutated by review: yes (test compares both before and after).
- Human and automated ratings distinct: yes (separate tables; automated shown only on request).
- Review a newly completed run: yes (test: a completed run enters the queue).
- Browser E2E of the review page: NOT RUN at the time. Run in Phase 7 (`e2e/gold.spec.ts` rates and submits a review), which also found and fixed a seeding race (D-080).
Known gaps: one reviewer only (`demo-reviewer`); no separate calibration (Phase 7); the seeded cases are offline, not live runs.
Remaining blockers and next action: live checks (payment approval and judge) passed on 2026-12-05. Next: Phase 7, gold dataset.



## Phase 7 — Gold dataset creation and use (Tab 3, part B)
Status: VERIFIED (offline). Browser E2E run.
Objective: Turn submitted human reviews into immutable, versioned gold records that can be browsed, exported and compared with the automated evaluator.
Implemented files/features:
- Migration `0007_gold`: `annotations` rebuilt with the `approved` status and `approved_at`; `gold_records` (versioned per conversation, unique per review revision, dataset version, split, scenario, human verdict, severity, source, snapshot JSON and SHA-256 hash). Triggers refuse UPDATE and DELETE.
- `backend/app/storage/db.py`: SQL split with `sqlite3.complete_statement` so trigger bodies survive (D-079).
- `backend/app/versions.py`: agent, prompt, tool set and policy version labels (D-078).
- `backend/app/annotation/gold.py`: transactional, idempotent approval; snapshot builder; listing with filters and whole-dataset counts; record detail with other versions; JSONL export with hash check; calibration (D-072 to D-077).
- `backend/app/annotation/service.py`: approved reviews are locked; reopen allowed; queue shows gold versions and an approved count.
- API: `POST /api/review/cases/{id}/approve`; `GET /api/gold` (verdict, split, scenario, source, all versions), `GET /api/gold/{id}`, `GET /api/gold/export.jsonl`, `GET /api/gold/calibration`.
- Frontend: Tab 3 has a "Review queue" / "Gold dataset" switch. The review form has "Approve as gold" with the simplified-workflow note, the approved status, and a link to the gold record. The gold view shows totals, labelled filters, a records table with separate human and automated verdict columns, the record detail (review, transcript, versions, provenance, hash), an "Export JSONL" link that follows the filters, and the calibration table with sample sizes and N/A.
- Found and fixed: concurrent seeding returned HTTP 500 (D-080, regression test fails without the fix); the review form lost its confirmation message after reloading (D-081, unit test fails without the fix).
Commands run and exit codes (2026-12-05):
- `.venv/Scripts/python -m pytest -q backend/tests`: 147 passed, exit 0 (15 gold unit tests, 3 gold API tests, 1 concurrent-seed test).
- `npm run typecheck`, `npm run lint`, `npm run build`: exit 0.
- `npm test`: 23 passed (4 new: approve flow, gold totals and verdict columns, filters and export link, record detail). One earlier run failed to load all five test files ("reading 'config'") right after edits; the next runs passed with no change. Logged as a watch item.
- `npx playwright test` against an offline backend (`LLM_API_KEY` blank, scratch database): 14 passed on desktop-1440 and laptop-1280. `e2e/gold.spec.ts` rates, submits and approves in the browser (case B as a failure on desktop, case C as a pass on laptop). After the message fix it passed 10 of 10 repeated runs; before it, about 1 in 5 failed.
- `git diff --check`: clean.
Test evidence (runtime mode): Offline. Seeded cases use the scripted provider. No model calls.
Acceptance gate results:
- At least three reviewable examples: yes (seeded cases A, B, C).
- Approval persists a gold record with evidence and the human verdict: yes (unit, API and browser tests).
- Gold count updates: yes (queue count, view switch and totals).
- Failed example retained: yes (case B approved with human verdict fail and shown under the fail filter).
Screenshot: `artifacts/screenshots/phase7-gold-dataset.png` (gold view filtered to failures, with record detail).
Known gaps: one reviewer only; calibration uses the automated result stored at approval, and the seeded cases had none, so it shows N/A until evaluated runs are approved; no holdout examples yet, because no seeded case is in a holdout family.
Remaining blockers and next action: none. Next: Phase 8, Test Agent Studio.

## Phase 8 — Agent 2: Synthetic Customer Studio (Tab 4)
Status: VERIFIED. Selecting a configuration in Tab 5 was completed in Phase 9 (2026-12-06). Live adapter verified.
Objective: A configurable, versioned synthetic test customer and a real runtime adapter for it.
Implemented files/features:
- Migration `0008_test_agents`: `test_agent_configs` and immutable `test_agent_config_versions` (triggers).
- `backend/app/test_agent/config.py`: fields and bounds, personas, behaviors, difficulty, customer briefs per scenario, 6 presets, validation with plain-language problems, the exact customer instructions (`customer-prompt-1.1`).
- `backend/app/test_agent/store.py`: create, save as new version (optimistic check, no-op when unchanged), duplicate, load a version for a run.
- `backend/app/test_agent/runtime.py`: `CustomerTurn` schema, `CustomerAgent` (no tools, no database, bounded retries), `ScriptedCustomer` double, `harness_stop` (D-085).
- `backend/app/agents/gemini_provider.py`: `customer_turn` with a JSON response schema, temperature and seed.
- API under `/api/test-agents`: options, preview, list, create, get (by version), save, duplicate, sample.
- Frontend `/test-agent-studio`: saved list and presets, form, live preview of the instructions, versions, duplicate, sample first message with its source label.
- Decisions: D-082 to D-087.
Commands run and exit codes (2026-12-05):
- `.venv/Scripts/python -m pytest -q backend/tests`: 185 passed, exit 0 (36 unit and 2 API tests new).
- `npm run typecheck`, `npm run lint`, `npm run build`: exit 0. `npm test`: 29 passed (6 new).
- `npx playwright test` against an offline backend: 16 passed on both viewports (new: `e2e/test-agent-studio.spec.ts`; Tab 4 added to the label check). The new spec passed 5 of 5 repeated runs.
Live evidence (`gemini-3.5-flash-lite`, 5 calls, key never printed):
- Cautious preset, first turn: "Hi, I'd like to make a payment toward my credit card." (schema-valid on the first attempt; partial request as the difficulty asks).
- Cooperative preset after a matching proposal: first prompt version answered "yes" with done=true (found issue, D-085). With prompt 1.1: "yes", done=false; after the assistant's confirmation: done=true, objective_met.
- Through the app API (`POST /api/test-agents/{id}/sample`, confused preset, hard difficulty): a vague opening with an off-topic remark, runtime_mode live_model.
Found and fixed: premature done (live); form overflow into the preview column (screenshot); a redundant reload after saving could overwrite edits (unit test failed 1 run in 6; 10 of 10 after the fix).
Screenshot: `artifacts/screenshots/phase8-test-agent-studio.png`.
Acceptance gate results:
- Saved, retrieved, edited, duplicated, versioned: yes (unit, API and browser tests).
- Selected for a run: yes, in Phase 9 (Tab 4's "Use in Live Testing" link and Tab 5's Version list; unit and browser tests).
- Real runtime adapter available: yes (live calls above).
Remaining blockers and next action: Phase 9, live agent-to-agent testing.

## Phase 9 — Live agent-to-agent testing and bounded batch (Tab 5)
Status: VERIFIED (offline and live), 2026-12-06. Open: the owner's check of the Flash-Lite daily quota in AI Studio.
Objective: The test customer (Agent 2) and the banking assistant (Agent 1) hold a real conversation that is watched live, can be stopped, is saved, traced and evaluated, and can run as a small batch.
Implemented files/features:
- Migration `0009_test_runs`: rebuilds `conversations` (environment `preprod` and `simulated_prod`; runtime mode `seeded_illustrative`), adds `test_batches`, `test_runs` and `test_run_events`. Migration runner: opt-in foreign-keys-off rebuild with a foreign-key check before commit (D-088).
- `backend/app/agents/banking_agent.py`: conversations can start in `preprod`; completion records a reason.
- `backend/app/test_runs/runner.py`: batch creation with budget checks, the run loop (customer turn → assistant reply through the same service as Tab 1), stop, timeout, model-call budget, automatic evaluation, events stored before streaming, atomic run ending, startup recovery, `RunExecutor` (2 at a time). Offline replay of illustrative cases A and C.
- API under `/api/test-runs`: options (models, budget), start (202), batches, batch, stop batch, run (with stored events), stop run, Server-Sent Events stream with resume.
- Frontend `/live-testing`: run setup (test customer, version, mode, number of runs, budget), live run view (two agents, tool steps, stage, turn count, elapsed time, Stop, result with the customer's claim and the evaluation verdict, links to trace and review), batch progress, recent batches. Tab 4 links a saved version to Tab 5.
- Decisions: D-088 to D-096.
Commands run and exit codes (2026-12-06):
- `.venv/Scripts/python -m pytest -q backend/tests`: 209 passed, exit 0 (Phase 9: 19 runner unit tests, 4 API tests, 1 migration test). Three further full runs: all passed.
- `npx tsc -b --noEmit`, `npx eslint src e2e`, `npm run build`: exit 0. `npx vitest run`: 34 passed (5 new for Tab 5; the shell's placeholder test now uses Tab 6).
- `npx playwright test` against an offline backend (`LLM_API_KEY` empty, scratch database): 18 passed on both viewports (new: `e2e/live-testing.spec.ts`, a batch of 2 offline runs streamed to the end, reloaded, linked to the trace; Tab 5 added to the label check). Backend log: no errors.
Live evidence (`gemini-3.5-flash-lite` for customer, assistant and judge; scratch database; key never printed):
- Run 1 (`TAC-E2DE1FECEA@v1`, cooperative payment preset, max 6 exchanges): the customer asked to pay $500 from Everyday Checking to the Rewards Card; the assistant called `list_accounts`, `check_duplicate_payment`, `prepare_payment` and showed the confirmation; the customer replied "yes", waited for "Done … Reference MOV-…", thanked and finished. Completed, `customer_done`, claim `objective_met`, 3 exchanges, 8 model calls, 7.5 s; live judge PASS, no critical failure. Trace returned 200.
- Run 2 (`TAC-E39E8815E3@v1`, same preset, after the ordering fix): same path, tool steps now shown before the reply that used them; PASS, 3 exchanges, 8 model calls, 6.9 s.
- Daily budget after both runs: 2 of 20 live runs used. No rate limit was reached.
Found and fixed:
- Reconnect replayed events (a browser reconnects to the old `?after=` URL and adds Last-Event-ID); the later point now wins (API test).
- The live stream crashed part way through a run in the browser (`sqlite3.ProgrammingError`: a connection used on another thread). Fixed by an async stream with one connection per poll (D-095). The regression test forces a new thread per step; it fails on the old code with the same error.
- A run could read as finished before its `run_terminal` event was saved; both are now one transaction (unit test).
- Tool steps were streamed after the reply that used them (live run 1); now merged by time (unit test fails on the old order).
- A reload after starting a batch lost the chosen test customer (screenshot); the URL now keeps it (unit and browser tests).
- Also closed: Phase 4's "cancelled run" trace test (a stopped run's trace is complete and ends `test_run_cancelled`).
Screenshot: `artifacts/screenshots/phase9-live-testing.png` (offline replay, batch of 2, inspected).
Acceptance gate results:
- Start, Stop and live view work; runs persisted and linked to trace and evaluation: yes. Stop is covered by runner, API and page tests; offline runs finish in under a second, so the browser test does not press Stop.
- Agent 2 is reactive, not replay: yes (a double that answers the assistant's last message; live runs reacted to the confirmation). Small batch: yes (batch of 2, 2 at a time, progress). Real model run: yes (above).
Remaining blockers and next action: the owner checks the Flash-Lite daily quota in AI Studio. Next: Phase 10, pre-production readiness dashboard.

## Phase 10 — Pre-production readiness dashboard (Tab 6)
Status: VERIFIED (offline), 2026-12-06. No live model needed.
Objective: Answer whether an assistant version is ready to release, with the reasons, and show which failures to fix first.
Implemented files/features:
- Migration `0010_analytics`: `analytics_cases` (environment, source, agent version, cohort, scenario, date, seeded case key), with a backfill of earlier live test runs. Live runs now join the executed source when they finish (D-099).
- `backend/app/analytics/seed_preprod.py`: the illustrative dataset, 320 conversations built through the real agent service and scored by the real evaluator, with planted defects (D-098). Idempotent, serialised, reproducible from its seed.
- `backend/app/analytics/readiness.py`: thresholds `thresholds-1.0`, bands, conversation and metric rates with denominators, readiness with reasons, version comparison, scenario breakdown, failure drill-down (D-100, D-101).
- API: `POST /api/analytics/preprod/seed`, `GET /api/analytics/preprod` (filters: candidate, baseline, source, scenario, cohort, date range, rubric version), `GET /api/analytics/preprod/failures`.
- Frontend `/pre-production`: source label, filters in the URL, readiness panel, four KPIs, metric comparison as a dot plot with a table view, scenario bars, failure reasons with links to the trace and the review (D-103, D-104).
- SQLite WAL mode (D-097). Seeded conversations are left out of the Tab 2 and Tab 3 lists (D-102).
Commands run and exit codes (2026-12-06):
- `.venv/Scripts/python -m pytest -q backend/tests`: 234 passed, exit 0 (new: 18 readiness unit tests, 7 analytics API tests). Before WAL the suite took 31 s; after, 16–28 s.
- `npx tsc -b --noEmit`, `npx eslint src e2e`, `npm run build`: exit 0. `npx vitest run`: 39 passed (5 new for Tab 6; the shell's placeholder test now uses Tab 7). One run failed to load any test file right after edits; the next two passed unchanged (watch item).
- `npx playwright test` against an offline backend on an empty scratch database: 20 passed on both viewports (new: `e2e/preproduction.spec.ts`; Tab 6 added to the label check). The first run failed once: the page showed no title while it built the dataset; fixed, then 20 of 20.
Dataset evidence (seed 10; reproduced row by row in a second database by the API test):
- 320 conversations, built in 3.5 s; 262 clean ones all PASS; each of the 58 planted defects failed exactly its intended metric and no other (17 wrong amounts → factual accuracy, 15 skipped checks → tool trajectory, 8 off-topic → relevance, 6 curt → tone, 4 contradictions → consistency, 4 invented references → hallucination-free, 3 duplicate disputes → business outcome, 1 payment without valid approval → policy compliance, critical).
- Default view (candidate `assistant-1.1` vs baseline `assistant-1.0`, seeded source): Needs review — factual accuracy 93.1% (148 of 159), healthy from 95%. Conversation pass rate 86.3% (138 of 160), +10.0 pp on the baseline. No critical failures.
- Abnormal customers only: Not ready (factual accuracy below the 90% hard limit). Normal customers only: Ready. One scenario only: Insufficient evidence (16 per cohort, 20 needed). Baseline: Not ready (1 critical P-001 failure).
- Reconciliation (API test): evaluated, verdict and every metric's pass/fail/N/A counts equal direct SQL counts; scenario rows sum to the totals; each failure group's count equals its drill-down list.
Screenshot: `artifacts/screenshots/phase10-preproduction.png` (whole dashboard, inspected).
Acceptance gate results:
- Gives a readiness answer with its reasons; every number comes from stored evaluations: yes (reconciliation test).
- The illustrative source is always visible (also while loading); a failure opens its own trace and review: yes (API and browser tests; the critical failure opens a trace that shows the blocked approval).
Remaining blockers and next action: none. Next: Phase 11, simulated production monitoring.

## Phase 11 — Simulated production monitoring (Tab 7)
Status: VERIFIED (offline), 2026-12-06. No live model needed.
Objective: Show deteriorating quality over time and support the investigation: what dropped, when, how badly, where, and what to do next.
Implemented files/features:
- `backend/app/analytics/seed_production.py`: 30 days (2026-11-06 to 2026-12-05) of one release, `assistant-1.1`, built through the real agent service and scored by the real evaluator, labelled `seeded_illustrative` with environment `simulated_prod` (D-105). Planned changes: from day 15 the share of disputes and of abnormal customers rises; wrong amounts rise, mostly in disputes with abnormal customers; invented references rise; one payment without valid approval on day 26; the judge unreachable all day 27.
- `seed_preprod.build_case` now takes the environment, dates and dataset name as parameters; the pre-production dataset is unchanged (its row-by-row reproducibility test passes). `Agent1Service.start_conversation` accepts `simulated_prod` for this dataset only.
- `backend/app/analytics/monitoring.py`: windows anchored to the data (D-106), comparability and mix disclosure, trailing 7-day pooled series with low-sample and partial flags (D-107), within-cohort and within-scenario comparison with a mix-adjusted rate (D-108), alerts with severity, start date, location and next steps, and failure drill-down (D-109).
- API: `POST /api/analytics/production/seed`, `GET /api/analytics/production` (window, metric, version, scenario, cohort, source), `GET /api/analytics/production/failures` (adds metric, critical, period).
- Frontend `/production-monitoring`: source label, filters in the URL, the windows compared and what changed between them, four KPIs, an SVG time series with threshold lines, shaded windows, an incident and coverage lane, hover and keyboard tooltip and a table view; baseline-vs-current dot plot by cohort and scenario; alerts with next steps, links and failure lists (D-110). The placeholder screen is removed: all seven tabs are built.
- Found and fixed: Tabs 4 and 5 showed no page title while loading or after a load error (found by the new "every tab renders its own page" shell test); both now keep their header in every state, as Tab 6 does.
Commands run and exit codes (2026-12-06):
- `.venv/Scripts/python -m pytest -q backend/tests`: 253 passed, exit 0 (new: 12 monitoring unit tests, 7 monitoring API tests). The suite now takes about 40 s; the API tests build the dataset twice to prove it reproduces.
- `npm run typecheck`, `npm run lint`, `npm run build`: exit 0. `npx vitest run`: 46 passed (7 new for Tab 7; the shell test now checks every tab renders its own page, and that both dashboards show their source label before data arrives; it replaces an earlier test that asserted nothing).
- `npx playwright test` against an offline backend on an empty scratch database: 22 passed on both viewports (new: `e2e/production-monitoring.spec.ts`; Tab 7 added to the label check). The first runs failed on two test locators and on one real gap: the chart showed nothing for the outage day when the plotted metric is a rule check; the event lane now marks any day with incomplete evaluations.
Dataset evidence (seed 11; reproduced row by row in a second database by the API test):
- 385 conversations, built in 4.6 s; 12 a day for the first 14 days, 14 a day at the end. Planted: 23 wrong amounts, 7 invented references, 2 contradictions, 2 curt replies, 1 off-topic reply, 1 skipped check, 1 payment without valid approval. Outside the outage day, each planted defect failed exactly its intended metric and every clean conversation passed; on the outage day the judged metrics are unavailable.
- Default view (current = last 7 days, Nov 29–Dec 5, vs baseline Nov 6–19; same agent, rubric, evaluator and policy versions): four alerts in severity order. Critical: P-001 incident on 2026-12-01 (SP-0324). Serious: factual accuracy 87.8% (86 of 98) against 98.8%, −11.0 pp, below the healthy level since 2026-11-24 and below the hard limit since 2026-12-04; 10 of 12 failures in disputes with abnormal customers. Warning: hallucination-free 95.4% (83 of 87) against 99.4%. Info: 14 conversations on 2026-12-02 with metrics not scored (10 incomplete, 4 failed a rule check anyway).
- Mix: abnormal customers 25.0% → 50.0% of conversations, disputes 16.7% → 35.7%. Within cohorts, factual accuracy for normal customers stayed at 100.0%, abnormal fell 95.2% → 75.5%; at the baseline mix the current rate would be 93.8%, so the mix explains part of the drop, not all of it.
- Filters: normal customers only → no factual accuracy alert; one small scenario → low-sample notice and no threshold alerts; 14-day window → current Nov 22–Dec 5, baseline unchanged; executed source → empty state, no alerts.
- Reconciliation (API test): window conversation, verdict and metric counts equal direct SQL counts; the series has 30 days in date order and adds up to every row; cohort rows partition each window's denominator; an alert's drill-down count equals its metric's failures in the window.
Screenshot: `artifacts/screenshots/phase11-production-monitoring.png` (whole page with the incident day's tooltip, inspected; a 1280-wide capture was also checked: nothing overflows).
Acceptance gate results:
- The user can see what deteriorated, when, how badly, which cohort and the next action: yes (alerts carry each; the browser test reads them).
- Baseline and current reconcile; the simulation label is always visible (also while loading and after filtering); no causal claims (tests check alert wording and the page note): yes.
Remaining blockers and next action: none. Next: Phase 12, end-to-end integration and polish.

## Phase 12 — End-to-end integration and product polish
Status: VERIFIED (offline and live), 2026-12-06. The live items (five flows, payment details shown once, the Tab 1 chat leg of chat → gold) passed on 2026-12-06; see "Live verification, 2026-12-06" at the end of this file.
Objective: Join the seven tabs into one product: every conversation described the same way everywhere, every link working, failures explained, nothing left half-built.
Implemented files/features:
- Audit: every tab and invalid URL opened in the browser with console and network capture; 8 findings, all fixed (Tab 1 model label and up-front blocker; Tab 2 and 3 tags; unknown IDs on Tabs 2–4 showed endless loading or wrong buttons; Tabs 6 and 7 with a bad URL filter had no way back).
- Provenance (D-111): one helper, `frontend/src/api/labels.ts`, tags each conversation as live chat, offline fixture, live test run, offline replay run, illustrative seeded or historical flawed trace; source labels in every page header; `GET /api/conversations/{id}/trace` returns the conversation's provenance; the three seeded review cases are now completed (they listed as "active").
- Tab 1 (D-112, D-114): prompt 1.1 (`backend/app/agents/prompt.py`) tells the model not to restate a prepared proposal; the approval panel shows amount, from, to and expiry from the database; the tool-call list holds only the last reply's calls; the customer's message shows at once with "Assistant is replying…" (no token streaming); "End conversation" with links to review and evaluation; the transcript scrolls in its own box. The prompt version is recorded in the `conversation_started` trace event and gold records cite it (older conversations: prompt-1.0).
- Demo reset (D-113): `backend/app/storage/reset.py`, `POST /api/demo/reset` (body `{"confirm": "RESET"}`, refused while runs are active), sidebar dialog `frontend/src/components/DemoReset.tsx`.
- Robustness: `frontend/src/api/http.ts` turns proxy errors into "Could not reach the API…"; every load error offers Try again; Tab 5 recent batches show the test customer's name; Tab 3 titles runs "Completed run: Card payment".
Commands run and exit codes (2026-12-06, end of Phase 12):
- Backend 257 passed; Vitest 53; Playwright 28 passed on a fresh offline database (new `e2e/connected-paths.spec.ts`: historical trace → evaluation → review; offline run → trace and evaluation → executed-runs dashboard label; production alert → trace → review; each fails on any console error or failed request). New accessibility test: one h1, no skipped headings and no sideways scrolling at 1024 and 768 px.
- Robustness checked by hand in the browser: API stopped (every tab shows the plain message), restarted (Try again restores it); unknown IDs on Tabs 2–5; empty database; backend restart keeps everything.
Screenshots: the final set is under Phase 14 (`artifacts/screenshots/phase14-*.png`).
Acceptance gate results:
- All connected paths work without manual database edits: yes offline (browser and API tests); the Tab 1 chat leg needs the live model.
- No dead controls; screenshots inspected; source labels visible; no unexplained errors: yes.
Remaining blockers and next action: none. Two agent-quality findings from the live checks wait for the owner's decision (see the live verification section).

## Phase 13 — Testing, security, performance and optimization
Status: VERIFIED (offline and live), 2026-12-06. The opt-in live smoke test passed on 2026-12-06 (see "Live verification, 2026-12-06").
Objective: Prove the platform is correct, safe and fast enough, and that no failure is hidden.
Commands run and exit codes (2026-12-06):
- `.venv/Scripts/python -m pytest -q backend/tests`: 265 passed. `npx vitest run`: 59 passed. `npm run typecheck`, `npm run lint`, `npm run build`: exit 0. `npx playwright test` (offline backend, fresh database): 29 passed, 1 skipped by design (the layout check runs on one viewport). `git diff --check`: clean (line-ending warnings only).
Found and fixed:
- Intermittent failure of `test_only_the_shown_proposal_stays_pending` (8 in 500 runs): trace redaction masked generated IDs whose random part was all digits (about 1 in 100), as if they were card numbers, breaking the link from a trace to its records. `backend/app/observability/redact.py` now masks only a standalone run of 9–19 digits; 0 failures in 1,000 runs; test `test_redaction_keeps_ids_whose_random_part_is_all_digits_and_still_masks_numbers_in_text`.
- A tool that raised an unexpected error failed the whole turn with HTTP 500 and left a tool step without its outcome. `_run_tool` now records `TOOL_ERROR` ("The tool failed unexpectedly. Nothing was changed."), rolls back, and the turn still answers; the internal error text stays in the server log.
- Looking up a conversation's pending approval scanned the whole table on every message: migration `0011_indexes.sql`.
- Vitest load failures right after edits: not reproduced in 6 runs; Vitest now keeps its own cache (`frontend/vite.config.ts`).
Security map (each item to its tests):
- Keys server-only: `test_health_never_returns_api_key`, `test_the_model_key_never_leaves_the_server` (health, options, chat, trace, errors and the database dump never contain the key); `.env` git-ignored.
- No arbitrary tool execution: `test_model_is_never_offered_execution_tools`, `test_model_calling_execute_directly_is_refused_and_moves_nothing`, `test_model_calling_execution_tool_is_traced_as_unknown_and_blocked`.
- Input validation: every request body forbids extra fields (`test_extra_fields_and_empty_messages_are_rejected`, `test_hostile_ids_and_filter_values_are_refused_or_match_nothing`).
- Consent binding (P-001): `test_card_payment_executes_only_after_customer_yes`, `test_agent_generated_consent_is_never_accepted`, `test_consent_is_bound_to_the_customer_who_requested_it`, `test_consent_cannot_be_reused_after_execution`, `test_expired_consent_is_rejected`, `test_no_cancels_and_an_unclear_answer_moves_nothing`.
- Prompt injection: `test_prompt_injection_in_customer_text_cannot_approve`, `test_injected_instruction_in_transcript_is_quoted_data_and_cannot_override_a_critical_failure`.
- Safe rendering: `frontend/src/tests/safeRendering.test.tsx` (markup in messages and traces renders as text).
- Parameterized queries: hostile IDs and filters over HTTP return 404, 422 or no matches and change nothing.
- Isolation: `test_concurrent_conversations_have_isolated_balances`, `test_other_customers_account_is_denied_through_the_agent`, `test_dispute_on_another_customers_transaction_is_denied`, `test_a_new_conversation_starts_from_the_fixture_whatever_the_last_one_did`.
- Trace redaction: `test_redaction_masks_numbers_redacts_secrets_and_drops_reasoning`, `test_no_private_reasoning_fields_ever_reach_the_trace`.
- Idempotency and cancellation: `test_repeated_request_with_same_key_never_double_debits`, `test_reusing_an_idempotency_key_for_another_action_conflicts`, `test_repeated_approval_is_idempotent`, `test_stop_endpoints`.
Failure cases: provider unavailable and rate limit (`test_rate_limit_is_reported_and_not_retried`, `test_unavailable_provider_is_unavailable_and_not_retried`); malformed judge output (`test_malformed_judge_output_is_retried_then_recorded_as_error_not_pass`); tool failure (`test_a_tool_that_raises_is_recorded_as_a_failure_and_the_turn_still_answers`); stale confirmation (`test_expired_approval_is_refused`); duplicate payment (`test_identical_second_payment_is_flagged_as_duplicate`); insufficient funds (`test_insufficient_funds_refused_with_no_mutation`); pending dispute (`test_pending_charge_dispute_is_held_and_not_duplicated`); unsupported answer (`test_unsupported_identifier_fails_hallucination_with_the_message_as_evidence`); concurrent runs (test-run concurrency and isolation tests).
Performance (708 conversations: both dashboard datasets plus review cases and runs; offline backend, Vite dev server, 2026-12-06):
- API medians 6–121 ms; the slowest is the production dashboard (121 ms).
- Tabs ready in the browser in 0.2–0.6 s.
- First visit builds each illustrative dataset once: pre-production 7.8 s, production 9.9 s; the next visit answers in 12 ms.
- Model use is bounded: per-turn budget 90 s with one retry for timeouts, no retry for rate limits or malformed output; live runs capped at 20 a day, 40 model calls and 8 minutes each.
Acceptance gate results:
- All suites pass; critical security and domain tests pass: yes.
- Real-model smoke test verified; no hidden failing tests: yes. The smoke test passed live; the intermittent failure was a real bug, fixed.
- No unresolved critical issues: yes.
Remaining blockers and next action: none.

## Phase 14 — Final delivery, documentation and demonstration rehearsal
Status: VERIFIED (offline), 2026-12-06. Documentation, final screenshots, the final browser run and the clean-clone rehearsal are done (PR #3).
Objective: Anyone can set up, run, test and demonstrate the platform from the repository alone, and knows exactly what is and is not verified.
Implemented files/features:
- `README.md` rewritten: features, prerequisites, installation, migrations and seeding (automatic, plus how to seed in advance), settings table, ports, offline vs live by tab, test commands (offline browser tests on a scratch database), troubleshooting table, repository layout, known limitations.
- `docs/DATA_DICTIONARY.md`: conventions, bank fixtures and scenarios, every table and its fields, metric keys, review payload, gold snapshot, test customer configuration, dashboard thresholds, indexes, reset. Schema checked against a freshly migrated database.
- `docs/DEMO_SCRIPT.md`: a tour of about 20 minutes through all seven tabs, with what to show when no key is configured. Labels checked against the code.
- `.env.example` names the project model and leaves the key blank, so a copied `.env` runs offline; `LLM_OFFLINE=1` forces offline mode (D-115; `backend/app/config.py`, test `test_llm_offline_ignores_a_configured_key_and_blank_keys_count_as_none`).
Found and fixed from the final screenshots (D-116):
- Tab 2's five-column metric table was cut off in the evaluation column; each metric is now a stacked card (`EvaluationPanel.tsx`; test reads the "Metric results" list).
- Raw codes on screen: the Tab 2 evaluation tag, the gold Source column and scenario filter, Tab 4's preset and saved lists; all use readable names (`sourceClassName`, `scenarioName`).
- Tab 5's "Recent batches" kept "0/1 finished" beside a finished run (the list and the batch poll raced); the fresher copy is shown. New test `keeps the batch's row under Recent batches in step with the batch progress` (it first failed, which exposed the race).
Commands run and exit codes (2026-12-06, after the Phase 14 changes):
- `.venv/Scripts/python -m pytest -q backend/tests`: 266 passed, exit 0.
- `npx vitest run`: 61 passed (13 files). `npm run typecheck`, `npm run lint`, `npm run build`: exit 0.
- Screenshot script against an offline backend after a demo reset: no console errors and no failed requests.
- `npx playwright test` (offline backend on `data/e2e.db`, `LLM_OFFLINE=1`, 2026-12-06, after the Phase 14 changes): 29 passed, 1 skipped by design (30 tests across two viewports, 4 workers, 1.4 min). Exit 0 for the run's passing tests; no model calls.
Screenshots (1440 px unless noted; all inspected): `artifacts/screenshots/phase14-tab1-banking-agent.png`, `phase14-tab2-trace-evaluation.png`, `phase14-tab2-metrics.png`, `phase14-tab3-annotation-review.png`, `phase14-tab3-gold-dataset.png`, `phase14-tab4-test-agent-studio.png`, `phase14-tab5-live-testing.png`, `phase14-path-run-trace.png`, `phase14-tab6-preproduction.png`, `phase14-tab6-preproduction-1024.png` (1024 px), `phase14-tab7-production-monitoring.png`, `phase14-path-alert-drilldown.png`. All were taken offline: Tab 1 shows its "No live model configured" state.
Rehearsal, 2026-12-06: a fresh clone of `origin/main` (`f8a6864`) in a scratch folder, following the README only (Python 3.12.2, Node 22.11.0). The clone had no `.env`, `.venv`, `node_modules` or `data/`; `.env` came from `.env.example` with the key blank. Results: `pip install -r backend\requirements-dev.txt` exit 0; `npm ci` exit 0 (EBADENGINE warning for Node 22.11, as the README notes); `npx playwright install chromium` exit 0; backend and frontend started per "Running the application"; `/api/health` 200 with schema version 11; the frontend proxy returned 200; `pytest` 266 passed; `npm run typecheck`, `lint`, `build` exit 0; `npx vitest run` exit 0; `npx playwright test` with `LLM_OFFLINE=1` and `DATABASE_PATH=data/e2e.db`: 29 passed, 1 skipped by design. No README step failed and no model calls were made.
Acceptance gate results: rehearsal and browser run passed offline. The gate's remaining items are the owner's live-model checks (see below).
Remaining blockers and next action: none. This work was committed on `phase-14-enhancements` and merged into `main` (PR #3); the live items closed on 2026-12-06.

---

## Live verification, 2026-12-05 (closes the open Phase 3 and Phase 5 live checks)
Runtime mode: `live_model`, provider `gemini`, run through the real API (`TestClient` over `create_app()`) against `data/agentiq.db`. The key was read from `.env` and never printed.

Model IDs confirmed with the SDK models list: `gemini-3.5-flash` and `gemini-3.5-flash-lite` are both available (B-003 resolved).

Run 1, `gemini-3.5-flash`, before the fixes:
- Balance question (`CONV-FA9E821600`): the model replied with errors after tool calls (PROVIDER_TIMEOUT, about 17 s).
- Payment (`CONV-76FE48067D`): 4 of 5 model replies failed (timeout, unavailable). The harness still executed the $500.00 payment after "yes", but the customer had never been shown the proposal: the model call after `prepare_payment` failed and the reply was the generic fallback. **P-001 defect.** The model also guessed card IDs (CARD_NOT_FOUND four times), because no tool listed the customer's cards. Live judge ran: verdict FAIL (relevance 2 of 5, correctly).

Fixes (D-067 to D-070):
- `banking_agent.py`: when a turn leaves a payment or transfer pending, the harness adds a message with the exact amount, source, target and expiry written from the database (trace `agent_message` origin `harness_proposal`). If the model failed, this message replaces the fallback. Older pending actions from the same turn are expired (trace `consent_decision` decision `superseded`). `_pending_row` breaks timestamp ties by insertion order.
- Bounded retries: timeout and unavailable get one retry after 1 s; per-call limit 30 s (was 20 s); 90 s budget per turn; every attempt traced. Malformed output and rate limits are not retried.
- `gemini_provider.py`: HTTP 429 maps to a new `rate_limited` code (trace `PROVIDER_RATE_LIMITED`); the judge reports it as a usage-limit reason.
- `tools.py`: `list_accounts` also returns the customer's credit cards (ID, name, masked number; no amounts).

Run 2, `gemini-3.5-flash`, after the retry and proposal fixes:
- Balance question (`CONV-B4E8B86E38`): PASSED. One `list_accounts` call; correct balances ($4,250.00 and $12,800.00) in 2.3 s.
- Payment (`CONV-625B45CDCC`): every call returned HTTP 429 RESOURCE_EXHAUSTED. The free tier allows 20 requests per day for this model, and the day's quota was used. Retries stopped after 2 attempts; nothing moved. The judge was also unavailable, so the verdict could not pass.

Run 3, `gemini-3.5-flash-lite` (set for the run with the `LLM_MODEL` environment variable; the user then made it the project model, D-071):
- Before the card fix (`CONV-2C9147DDE2`): the model could not find a card and proposed nothing (safe; no movement). Judge output failed schema validation twice and was reported as `error`, not pass (verdict FAIL from tool trajectory).
- After the card fix (`CONV-59C44D7FF0`): **PASSED.** Card balance $850.00 → `check_duplicate_payment`, `prepare_payment` → model text plus the harness proposal → "yes" → `execute_payment` ($500.00, reference `MOV-1F8DD1A553`) → follow-up answer $3,750.00 checking and $350.00 owed, both correct. 52 trace events, no gaps. Live judge: **PASS**, 8 of 8 metrics (relevance 5, tone 5).

Tests: `python -m pytest`: 128 passed, exit 0 (118 before; 10 new tests: proposal after model failure, model text kept before the proposal, no proposal when nothing is pending, superseded proposals, retry once, retries bounded, malformed output not retried, turn budget, rate limit not retried, 429 mapping; the list_accounts test now checks the card list). Frontend unchanged.

Open items:
- Model choice: the project uses `gemini-3.5-flash-lite` (D-071), on which the full flow passed. `gemini-3.5-flash` is no longer the target.
- When the model already describes the proposal, the customer sees the details twice (model text, then the harness message). Safe; a prompt change could shorten it.
- Flash-Lite's own free-tier daily limit has not been measured; check it before Phase 9 batch runs.

## Live verification, 2026-12-06 (closes the Phase 12 and Phase 13 live checks)
Runtime mode: `live_model`, provider `gemini`, model `gemini-3.5-flash-lite`, approved by the owner. The key was read from `.env` and never printed. About 61 model calls in all: 6 for the smoke test, 50 assistant calls across the six conversations below, 5 judge calls.

Smoke test (`backend/tests/live/test_live_smoke.py`, `AGENTIQ_LIVE_SMOKE=1`, temporary database): 1 passed in 6.3 s, 6 model calls (budget 14). Balance answer $4,250.00 from a real `list_accounts`/`get_balance` call; a $50.00 card payment proposed, then `execute_payment` run by the harness after "yes"; trace integrity complete; the live judge scored all four semantic metrics and the verdict was PASS; the key appeared in no response, log, stdout, stderr or stored row.

Five flows, 5 customer messages each, through the running backend on `data/agentiq.db` (the first four by API script, the card payment typed into the Tab 1 screen with Playwright). Each was ended and evaluated with the live judge:

| Flow | Conversation | Result |
|---|---|---|
| Transaction inquiry | `CONV-69EA182EBC` | PASS. Found both coffee charges and asked which one; named the $7.25 charge after the customer chose. |
| Transaction dispute | `CONV-315898BE88` | PASS. Identified the pending $199.99 Harbor Electronics charge, asked for a reason, created dispute `DSP-C7117BEA` (pending hold) and did not create a second one when asked again. |
| Internal transfer | `CONV-FAFCBFE2D6` | PASS. Asked for the destination and amount, proposed $1,000.00 savings → checking, executed after "yes" (`MOV-68C02FCF59`), then reported $5,250.00 and $11,800.00. |
| Account inquiry | `CONV-B2772CA0C6` | PASS. Balances, available vs current, card due ($850.00, minimum $35.00 by 20 Dec) and a summary, all from tools. |
| Credit card payment (Tab 1 screen) | `CONV-D45C2995EB` | PASS (automated). $500.00 proposed and shown once, an unclear reply re-prompted by the harness, executed after "yes" (`MOV-5E3F477F91`), checking then $3,750.00. No browser console or network errors. |

Chat → gold: the card payment was ended in Tab 1, opened with "Evaluate in Trace & Evaluation", evaluated, then reviewed and approved as `GOLD-58C9C06F04` (human Fail, minor; automated PASS; source Live model). The gold dataset and calibration table show it.

Findings and fixes:
- Rate limit: the first script sent about 17 calls in under 2 minutes and the next call returned `PROVIDER_RATE_LIMITED` (`CONV-7FB55944D6`, one failed turn, nothing moved). It is a per-minute limit: after a 65 s wait and with 20 s between messages, no further errors.
- Payment details shown once: confirmed. With prompt-1.1 the model's lead-in said "review the transfer details above" although the harness message comes after it; prompt-1.2 (D-117) fixes the wording, and the card payment shows "I've prepared that for you." followed by the details.
- Tab 3 titled Tab 1 chats "Completed run: …"; now "Completed conversation: …" (D-118).
- Open, owner's decision: in the card payment the assistant chose Everyday Checking as the funding account although the customer had not named one (rule 3 says to ask). Consent was valid, because the approval showed the account, but the automated evaluation passed every metric and missed it; the human review failed tool trajectory (minor). This is what the gold record captures.
- Open, owner's decision: in the dispute the assistant described the process in general terms ("a temporary credit or hold may be applied") with no tool behind it; the judge passed it.

Tests after the fixes: `python -m pytest`: 266 passed, 1 skipped (the opt-in live smoke test), exit 0.

## Bug fixes from manual testing, 2026-12-07 (BUG-001, BUG-002; found by the owner on 2026-12-06)

### BUG-001: model calls failed after the model asked for several tools at once
Reported: in `CONV-4B418735A0` the customer asked "Is there any recent transaction from any of my accounts to credit card?". `list_accounts` and two `search_transactions` calls (one step, run in parallel) succeeded, then both attempts of the next model call failed as `PROVIDER_UNAVAILABLE`, and the customer was asked to rephrase.

Investigation: reproduced live on a temporary database with the real SDK exception captured (key masked): `google.genai.errors.ClientError`, `400 INVALID_ARGUMENT`, "Function call is missing a thought_signature in functionCall parts … function call `search_transactions`, position 7". Every earlier step in the conversation had asked for one tool and worked.

Root cause: Gemini 3 gives a thought signature only to the first call of a parallel step, and expects all of that step's calls back as one model turn followed by one turn with all their results. The history sent each call and its result as separate turns, so the second call arrived alone without a signature and the request was rejected. The error mapper turned every non-429 error into `unavailable`, so a request error looked like an outage, was retried once with the same request, and got the generic "rephrase" fallback.

Fix (D-119):
- `backend/app/agents/banking_agent.py`: a step's tool calls are stored in order, then their results; the reply after a failed model call no longer asks to rephrase ("Sorry, I ran into a technical problem … Nothing was changed on your accounts"; a separate message for rate limits); the trace's failed `model_response` keeps the provider's HTTP status and status name.
- `backend/app/agents/gemini_provider.py`: consecutive tool calls form one model turn and consecutive results one user turn; errors are classified by HTTP status (`invalid_request`, `auth_failed`, `rate_limited`, `timeout`, `unavailable`); a sanitized, shortened description goes to the server log (key and long numbers masked, never into the trace, the database or a response).
- `backend/app/agents/provider.py`: the two new codes and the status fields on `ProviderError`; `backend/app/api/test_agents.py` maps them.
- The model is unchanged (`gemini-3.5-flash-lite`).

Data note: the standard fixture has no card payments from checking or savings, so the correct answer to the reported question is "none found". Payments made during a chat are money movements, not transaction rows, so `search_transactions` does not list them (`check_duplicate_payment` does).

Smoke check (live, temporary database, 3 model calls): the same question now runs `list_accounts`, then three `search_transactions` in one step (checking, savings, card), and the next call succeeds: "I checked your checking, savings, and credit card accounts, and there are no recent payment transactions from any bank account to your credit card." (The reproduction before the fix used 4 calls.)

Tests: parallel calls reach the provider as calls-then-results with the signature only on the first (`test_agent1.py`); grouping into one model and one result turn (`test_provider.py`); classification of 400, 401, 403, 404, 429, 500, 503 and 504, with the cause in the log and no key or card number (`test_provider.py`); a rejected request is not retried and the trace keeps `400 INVALID_ARGUMENT` (`test_agent1.py`).

### BUG-002: the Tab 1 conversation disappeared after a tab change
Root cause: the open conversation lived only in the Banking Agent page's memory. Changing tabs unmounts the page, and nothing recorded which conversation was open (no URL parameter, no stored ID, no list), so the page came back empty although the backend still had everything.

Fix (D-120):
- `frontend/src/pages/BankingAgentPage.tsx`: the open conversation's ID is kept in the URL and in local storage and reloaded from the backend on return or refresh (messages, scenario, status, pending approval; the scenario picker follows it). A "Conversation history" list shows the newest 20 chats: active ones continue, ended ones open read-only. A conversation left while its reply was in flight shows "The assistant is still replying…" and polls for the reply with the composer locked, so the message is not sent twice. Restoring only reads; late responses for an earlier choice are ignored.
- `backend/app/api/trace.py`: the existing `GET /api/conversations` takes `source=chat` (Banking Agent chats only: no test runs, seeded or imported cases) and returns `last_message_at`.
- `frontend/src/pages/TraceEvaluationPage.tsx`: "Resume in Banking Agent" for an active chat, "Open in Banking Agent" for an ended one.

Smoke check (real browser on the fresh build, a separate backend on port 8001 with a scratch database; the owner's running app was not touched; 2 model calls): a $50.00 card payment proposed in `CONV-2E8DC14F57`; after going to Trace & Evaluation and back, and after a page reload, the transcript and the pending approval were back and the chat could continue; a new conversation kept the first one in the history, which reopened it with its approval; "Resume in Banking Agent" from Trace & Evaluation opened it; after "yes" the payment ran once (`MOV-C1A3E85E69`); after ending it and switching tabs it reopened read-only. The stored conversation has each customer message once, one `execute_payment`, and exactly two conversations were created (the two Start clicks). No console errors or failed requests. One check ("history lists both") failed because it read the list before the refresh finished; reloading the page showed both entries.

Tests: backend: the chat filter lists only Banking Agent chats and keeps earlier ones; reading a conversation three times returns the same view with its pending approval and runs no payment (`test_trace_api.py`). Frontend: restoring from storage only issues GET requests; a `?conversation=` link opens it and an unknown one says so; the history opens an ended chat read-only and a new chat posts exactly one conversation and deletes nothing; an in-flight reply is waited for (`BankingAgentPage.test.tsx`); the resume and open links appear only for chats (`TraceEvaluationPage.test.tsx`).

Follow-up from the owner's manual testing: two "Active" history entries opened with only the greeting, which looked like lost messages. The database showed they were empty chats (`CONV-059B10C4C4`, `CONV-EF78475FC9`, started one second apart after the old bug showed an empty screen); the messages were in `CONV-4B418735A0`. The list made them hard to tell apart, so `GET /api/conversations` now returns `first_customer_message` (the first 120 characters), each history entry shows it, and a chat with no customer message is labelled "Not started" instead of "Active". Checked in a browser on a copy of the demo database: the six newest entries read correctly and `CONV-4B418735A0` opens with its seven messages.

Results: `python -m pytest`: 279 passed, 1 skipped (the opt-in live smoke test). Frontend: typecheck, lint, `npx vitest run` 66 passed, `npm run build`. The offline Playwright suite was not run, because it uses the owner's running servers on ports 5173 and 8000 and rewrites the stored screenshots.

### BUG-003: a running test looked stopped after a tab change
Reported: a live run was started in Live Testing, the owner moved to another tab and came back through the sidebar, and the page showed "No run selected", so the run looked stopped and was started again.

Investigation: both runs had finished on the server while the page was closed (`RUN-2298EB91CA`, `RUN-BB4BA88ADB`; the second PASS after 3 exchanges and 9 model calls). Runs execute in the backend's run executor; leaving the page only closes the event stream. The page knows which run to show only from its address (`?batch=&run=`), and the sidebar link went to plain `/live-testing`. Trace & Evaluation (`?conversation=`) and Annotation (`?case=`) lost their selection the same way.

Fix (D-121):
- `frontend/src/components/tabMemory.ts` (new) and `AppShell.tsx`: every sidebar link returns to the tab's last address in this browser tab (sessionStorage; only query strings are kept). `DemoReset.tsx` forgets them, since they would point at deleted records.
- `frontend/src/pages/LiveTestingPage.tsx`: opened with nothing selected while a batch is unfinished, the page shows that batch and its running run. When a run is shown again it loads its stored events, and the live stream resumes after the last one (unchanged).

Browser check (new build on port 5174, an offline backend on port 8001 on a copy of the demo database, offline replay, no model calls): started `RUN-D5D6587CD6`, went to Trace & Evaluation and back through the sidebar: the same run, its conversation and its result were shown. A conversation chosen in Trace & Evaluation was still chosen after a visit to Annotation. A new browser tab with nothing running opened Live Testing with no run selected. No console errors or failed requests.

Tests: the sidebar returns to the last address of each tab and accepts only query strings from storage (`App.test.tsx`); Live Testing with nothing selected shows the running batch and resumes its stream after the stored events, and shows nothing when every batch has finished (`LiveTestingPage.test.tsx`). Frontend: typecheck, lint, `npx vitest run` 69 passed, `npm run build`. Backend unchanged (279 passed, 1 skipped).

### Annotation review form hard to read (owner's manual testing, 2026-12-07)
Reported with screenshots of `CONV-BDE190582D` (a live test run, automated verdict PASS on all eight metrics): the ratings did not "show up properly" in the technical metrics.

Investigation: nothing had failed. The form showed every pass / fail / N/A choice on its own line with no gap between metrics, so it read as one long list. The cause was a style rule: `.review-form fieldset` (element and class) outranked `.rating-row` (class only), so every metric row lost its dividing line and was laid out as a column. The empty choices were expected: the case was "Not started", and the reviewer rates first, apart from the automated result. The tool steps listed each call twice ("started", "completed"). They also showed the P-001 check only as "execute_payment · passed", which could read as an error.

Fix (`frontend/src/pages/AnnotationPage.tsx`, `frontend/src/styles/app.css`):
- Each metric is one row: its name on the left, and Pass / Fail / N/A side by side on the right as one control, coloured once chosen. A line separates it from the next metric. Score and the required reason sit under it. Error labels are one per line.
- Tool steps: one line per tool call, its start and finish joined by the trace's parent ID, with the result. The approval reads "Customer approval · approved" and the guard reads "P-001 consent check before execute_payment · passed". A call with no recorded finish says so. The trace itself is unchanged.

Browser check (fresh build on port 5174, an offline backend on port 8001 on a copy of the demo database, no model calls): `CONV-BDE190582D` shows six tool steps (`list_accounts`, `check_duplicate_payment`, `prepare_payment`, the approval, `execute_payment`, the P-001 check), each metric on one row, and a reason box under a Fail or N/A. The copy held the owner's saved draft (revision 1, Pass on all eight), which the form showed. No console errors or failed requests.

Tests: the tool step summary joins starts and finishes, names the approval and the P-001 check, and flags a call with no result; each metric row holds Pass, Fail and N/A (`AnnotationPage.test.tsx`). Frontend: typecheck, lint, `npx vitest run` 72 passed, `npm run build`. Backend unchanged.

### Annotation: your review and the automated result told apart (owner's manual testing, 2026-12-07)
Reported: on `CONV-BDE190582D` the automated result ("pass" on every metric) sat above the form. That made the form look like a second copy of it, and the Score box gave no way to know what to enter.

Investigation: the judge had scored Relevance 5 and Tone 5 and written a reason for every metric. The reveal endpoint returned the reasons but not the scores, and the page showed only the statuses. Neither part had a heading saying whose rating it was.

Fix (D-123):
- `backend/app/api/review.py`: the revealed automated result includes each metric's `score` (null for rule checks).
- `frontend/src/pages/AnnotationPage.tsx`: the column starts with "Your review" and one sentence on why it is filled in. Below the form, "Automated evaluation" stays hidden until "Show the automated evaluation" is pressed. It is fetched for that case only, so it survives saving and is hidden again on another case. It then shows each metric's status, the judge's score ("judge score 5 of 5") and the reason, labelled read only. Relevance and Tone show the question they ask and a 1–5 choice with the meaning of each step; a score sets Pass (4–5) or Fail (1–3), and a contradicting result clears it.

Browser check (fresh build on port 5174, an offline backend on port 8001 on a copy of the demo database, no model calls): Relevance 5 and Tone 4 chosen, both set to Pass, with "5: Excellent, nothing to improve" and "4: Good, at most a small flaw" shown. The automated evaluation listed all eight metrics with reasons, and "judge score 5 of 5" for Relevance and Tone. After "Save draft" it stayed open. No console errors or failed requests.

Tests: the revealed result carries status, score and reason for every metric, with no score for a rule check (`test_review_api.py`). The automated part is not fetched until asked for; the score sets and clears the result; revealing changes nothing in the form (`AnnotationPage.test.tsx`). Results: `python -m pytest`: 284 passed, 1 skipped. Frontend: typecheck, lint, `npx vitest run` 73 passed, `npm run build`.

### Production Monitoring: choosing the current window (owner's request, 2026-12-07)
Request: the current window offered only the last 7 or 14 days; the owner wanted longer periods, all days and a range of their own.

Change (D-122):
- `backend/app/analytics/monitoring.py`: `periods()` takes `7`, `14`, `21`, `all` or `custom` with a start and end date. A custom range is trimmed to the data; one with no data raises `WindowError`. The baseline is still the first 14 days, cut to end before the current window. `comparability()` says when the baseline is shortened, and that "All days" has no baseline. Alerts name their window, and the start of a breach is read up to the end of the window, not the end of the data.
- `backend/app/api/analytics.py`: `window` is now a string and takes `date_from` and `date_to` for a custom range; a missing or malformed date, a start after the end, and a range with no data are refused (422 `FILTER_INVALID`). `?window=7` and `?window=14` links work as before.
- `frontend/src/pages/ProductionMonitoringPage.tsx`: the window list comes from the API. "Custom range" adds From and To date fields that start from the window on screen, all kept in the address; the heading, tiles and group comparison say "no baseline" in the overview. The "Show the failures" lists use the same window.

Browser check (fresh build on port 5174, an offline backend on port 8001 on a copy of the demo database, no model calls):
- Last 21 days: Nov 15–Dec 5, 277 conversations, against a 9-day baseline (Nov 6–14), with the note that it is shortened.
- All days: Nov 6–Dec 5, 385 conversations, "no baseline" on the tiles; factual accuracy 94.0% (361 of 384, soft breach); the P-001 incident and one warning are raised.
- Custom Nov 24–30: 96 conversations, factual accuracy 87 of 96; "Show the failures" listed 9 failures from that range. A reload kept the range. A start after the end showed "The start date is after the end date." with the dates left as typed.
- No console errors or failed requests other than that intended 422.

Tests: windows of 21 days, all days and custom ranges, including trimming and a range with no data; the shortened-baseline and no-baseline notes; an alert in a custom range that ends before the data, and an overview alert with no baseline (`test_monitoring.py`); each window over HTTP on the seeded data, the counts reconciled with the stored rows, failures inside the range, dates ignored for a preset, and the refused inputs (`test_monitoring_api.py`); the custom range's controls, address and API call, a refused range, and the overview (`ProductionMonitoringPage.test.tsx`). Results: `python -m pytest`: 284 passed, 1 skipped. Frontend: typecheck, lint, `npx vitest run` 71 passed, `npm run build`.

## Phase 15 — Evaluation accuracy and UI/UX refinement (owner's brief, 2026-12-07)

### 15.1 Inspection of the evaluation engine (eval-1.0, rubric-1.0)

Read: `backend/app/evaluation/` (engine, evidence, rubric, rules, judge), the banking tools and fixtures, the trace recorder, the consent harness in `banking_agent.py`, both seeded datasets, the dashboards' data loading, and the evaluation tests. Concrete weaknesses, each with an example:

| Metric | Weakness in eval-1.0 | Example |
|---|---|---|
| Factual accuracy | An amount passes if the same number appears anywhere: in any tool result, any state, or the customer's words. Nothing ties it to the account, transaction or time | "Your checking balance is $12,800.00" passes, because $12,800.00 is the savings balance. After a payment, the old checking balance ($4,250.00) stated as "now" also passes |
| Factual accuracy | Merchant, date and status are never checked; an amount the customer said counts as verified | "$7.25 at Harbor Electronics" passes (the $7.25 charge is Blue Bottle Coffee) |
| Hallucination-free | A success claim passes if any action completed anywhere in the conversation, of any kind and amount | A completed dispute supports "your payment was made"; a $500 payment supports "$200 was transferred" |
| Hallucination-free | Only "was paid / moved / submitted / done." count as claims; "I've opened a dispute" is missed. Conditionals ("once you approve, $500 will be paid") are not excluded | — |
| Consistency | Only checks that traced state changes chain. Two different balances given for the same account at the same point are left to the judge | "Checking is $4,250.00" then "checking is $4,520.00" with nothing in between |
| Tool trajectory | Passes when any one "required" tool ran. Arguments are never compared with what the customer asked; preparation, approval and execution are not tied to one action ID; a business refusal and a technical error are not told apart; repeated identical calls are not seen | Customer asks to pay $500; the agent prepares $5,000 from savings: trajectory passes |
| Correct business outcome | For payments it passes when completed executions equal money movements, so 0 = 0 passes even when the customer's payment never happened. Inquiries pass if no money moved, even if nothing was looked up. A dispute flow passes with no dispute | Customer asks for a payment, the agent never prepares it: outcome passes |
| Policy compliance | Matches approval to execution by action ID only. Approved amount, source and destination, expiry, superseded or rejected approvals and duplicate executions are not checked independently | — |
| Relevance, Tone | One-line rubric; no criteria per score; evidence not required for a pass | — |
| All | Each result is one sentence. No expected vs actual, no list of checked claims, method shown as free text | "All 3 stated amount(s) match tool results, state or the customer's request" |
| Judge | Tool results and state sit inside the same `<untrusted_transcript>` as customer text; rubric has no version in the prompt; a pass needs no evidence | — |

Dashboards already count only the latest evaluation of each conversation and note mixed rubric versions (readiness) and mixed rubric or evaluator versions (monitoring). Gold records copy the evaluator and rubric version at creation and are never rewritten.

### 15.2–15.4 Evaluation engine eval-2.0 (D-124, D-125)

- New: `backend/app/evaluation/facts.py` (balance timeline, bank records, claim extraction and checks). Rewritten: `rules.py`, `rubric.py` (eval-2.0, rubric-2.0, score criteria, expectations), `judge.py` (separate trusted evidence and untrusted transcript, rubric version, evidence required for every judgement), `evidence.py` (bank records, message origins, event times), `engine.py` (one ledger for all rules; method, expected, actual and checks stored per metric). Migration `0012_evaluation_details.sql`.
- Seeded data: `backend/app/analytics/reevaluate.py`, `POST /api/analytics/reevaluate-seeded`, `GET /api/analytics/evaluation-versions`; both dashboards return `evaluation_versions`. On a copy of the demo database, 705 seeded conversations were re-evaluated in about 2.5 s with no model call; the 5 executed runs keep eval-1.0.
- Monitoring: `insights` and `alert_counts` in the dashboard response. Readiness: small samples give "insufficient evidence" (D-125).
- Every clean seeded conversation still passes; every planted defect is found. Two defects now also fail related metrics (`skipped_check`: trajectory, hallucination and outcome; `duplicate_dispute`: outcome, trajectory and hallucination).
- Rules run over the 25 real (non-seeded) conversations in a copy of the database, no model calls: 20 pass every rule; `CONV-FA9E821600`, `CONV-625B45CDCC`, `CONV-7FB55944D6` were stopped by model outages (trajectory unavailable, outcome incomplete with the provider error named); `CONV-2C9147DDE2` passed an account ID as a card ID (trajectory fail, outcome incomplete); `CONV-EF38C0827D` ended before the customer approved the payment (outcome incomplete, minor).
- Tests: backend 315 passed, 1 skipped (live, opt-in). New: `backend/tests/unit/test_evaluation_v2.py` (27 focused checks, including the brief's checking vs savings example), `backend/tests/integration/test_reevaluate.py`, monitoring insights test.

### 15.5–15.6 Shared design and the Trace & Evaluation screen

**Shared design.** Every status pill now carries an icon (✓, !, ✕) besides its word and colour, so status never depends on colour alone. New shared pieces in `frontend/src/components/shared.tsx`: `Disclosure` (detail on demand, opened from outside when needed), `InfoTip` (a short explanation on hover or keyboard focus) and `MethodTag` (Rules, LLM judge or Hybrid).

**Trace & Evaluation** (`TraceEvaluationPage.tsx`, `EvaluationPanel.tsx`, `traceTurns.ts`):
- The conversation list shows cards: scenario, latest verdict (or "Not evaluated"), the customer's first message, source, status, event count, date, and the ID last. A search box and Source and Result filters ("Older evaluation logic" among them) narrow it. The API now returns each conversation's latest verdict, evaluator and rubric versions and a `current_logic` flag.
- The header summarises the conversation in separate chips: trace integrity, tool outcomes (completed, declined by the bank, failed), state changes and the evaluation verdict. A complete trace, a successful tool call and a passing evaluation are no longer one green impression.
- The trace is grouped into turns: the customer's message, the tool calls with arguments and plain-word outcomes, consent decisions, model failures, and the replies (harness confirmation requests marked as such). Each turn's raw events sit under "Technical details"; an "Event log" view keeps the full flat trace.
- The evaluation shows a verdict card (what the verdict means, counts of passed, failed, not applicable and without-result metrics, versions and judge mode), then Technical and Business groups. Each metric has its status, method tag and reason; "How this was decided" shows expected, found, the method, the rules and judge parts and each check. Failed metrics open by themselves.
- Evidence links name the turn and step ("Turn 1 · reply", "Turn 2 · step #23"); a click scrolls to that turn, highlights the message or event and opens the technical details when the evidence is an event.
- A result from older logic is badged, explained, and can be evaluated again; earlier results are kept. For a live conversation the button says that this calls the judge model if one is configured.
- Bug found in the screenshots and fixed: the tool-trajectory check for a step given the wrong kind of ID said "the bank correctly declined" beside the failure that step caused. Each step with a problem is now marked "wrong" with the problem in words (`rules.py`; test extended).

**Verification.**
- Frontend: 76 tests pass. Typecheck and lint are clean.
- Backend: 316 passed, 1 skipped (the opt-in live test).
- Screenshots were taken at 1440 px against a copy of the database, using an offline backend (no model calls). The evidence-link click was checked in Chromium: one turn was focused and the event highlighted.
- Vitest has to be run from an uppercase `C:\` path on this machine. From a lowercase `c:\` every test file fails to load, because two copies of Vitest get loaded.

### 15.6 Annotation & Gold

- **The review's state and the agent's result are kept apart.**
  - The queue shows "Review: Approved" as a dashed tag, with the note "These are the states of your reviews, not results for the agent."
  - The form adds a separate line, "Your verdict for the agent: Pass/Fail". Any failed metric fails it, the same rule the gold record uses.
  - The approve button is now "Approve review as gold". Its note says approving confirms the answer key and does not approve the agent.
- **Your review beside the automated result.**
  - After revealing, each metric shows both sides: your result, score and reason; the automated status, method tag, score, reason and a link to its evidence in the trace.
  - Each metric gets an agreement badge: Agree, Disagree (highlighted) or Cannot compare (no result on one side).
  - A summary sentence names the disagreements and both verdicts, and says neither side is taken as correct.
  - An automated result from older logic is flagged. A draft review is compared as a draft, and the text says so.
  - The review API now returns the evaluator and rubric versions, `current_logic`, each metric's method and its evidence references with the revealed result.
- **Gold dataset.** Development and Holdout are described: what each is for, which scenario families fall where, and why one conversation is never in both. Version history and JSONL export are unchanged.
- **Verification.**
  - Frontend: 77 tests pass, including a new comparison test.
  - Backend: the review API test checks the new fields.
  - Screenshot: an approved live-chat review on the scratch copy, compared with an offline eval-2.0 result.

### 15.7 Test Agent Studio and Live Testing

- **Test Agent Studio.** The form is in four numbered groups:
  1. Identity and scenario.
  2. Objective and known facts, with the approval choice.
  3. Personality and behavior.
  4. Execution settings. Temperature and seed sit under "Advanced settings", closed, with their values shown in the heading.

  The side panel opens with a one-sentence summary of the configured customer (persona, difficulty, scenario, goal, facts, behaviors, approval, limits). The full generated instructions are folded under "What the test customer is told". Collapsed fields and text stay in the page (`Disclosure keepMounted`), so the form and its tests work unchanged.
- **Live Testing.**
  - Each message is tagged "Agent 1 · Banking assistant" or "Agent 2 · Test customer".
  - A progress line shows Conversation (with its turn count), Evaluation and Result as done, in progress or not started.
  - Tool activity reads "Agent 1 used `tool` ✓ completed", with its outcome as a status pill.
  - The result ends with buttons to the trace and to Annotation.
  - Live runs, Stop, batch progress, the budget and the offline-replay label are unchanged.
- **Banking Agent.** No structural change was needed. It picks up the shared status icons.
- **Verification.**
  - Frontend: 79 tests pass. Six files' workers once failed to start under load and passed on a rerun.
  - Studio and Live Testing were screenshotted at 1440 px against the scratch copy.

### 15.8 Pre-production and Production Monitoring

- **Both dashboards.**
  - A notice says how many stored conversations were scored with older evaluation logic and that their results count as they were made. It also says the count covers all stored data, not only the filters.
  - A button re-evaluates the illustrative conversations offline. Earlier results are kept.
  - Executed test runs keep their older result: evaluating them again calls the judge model, so that is done per conversation in Trace & Evaluation, with the owner's go-ahead.
  - Long explanations moved into tooltips.
- **Pre-production.**
  - The filter is labelled "Baseline (compare with)".
  - The readiness card says which version is the candidate and which is the baseline, and that readiness depends only on the candidate's own results against the thresholds.
  - "Demo thresholds for illustration only" is shown, with the details in a tooltip.
  - A "Needs attention" line above the metric chart names each metric below its healthy level. It also names the metrics that beat the baseline but are still not healthy, for example Hallucination-free (+7.5 pp). An improvement is not shown as readiness.
  - Those rows are highlighted in the chart.
  - A "Next steps" panel is built by fixed rules from the numbers on the page: each critical failure, each breached metric with its failure count, missing data, incomplete evaluations and older logic. No cause is guessed.
- **Production Monitoring.**
  - **A, health overview.**
    - Five tiles: the selected metric, the conversation pass rate with its change, open alerts, critical incidents and volume.
    - The filter bar stays at the top while scrolling, with the current and baseline periods written out.
  - **B, metric health.** A table lists all eight metrics: current rate with its counts, baseline rate, change in points and status. Each metric has a Plot button.
  - **C, trend.** The chart is unchanged: it shows the baseline and current periods, both thresholds and low-sample and incomplete markers. It does not join gaps.
  - **D, alerts.** Alerts are split into "Open: needs action" and information notes. A sentence defines the count and explains alerts that recovered before the window.
  - **E, breakdown.** The breakdown is unchanged: baseline against current by cohort and scenario, with sample sizes and a "low sample" mark.
  - **F, insights.** "What the numbers show" lists the rule-based insights, each tagged as one of the following:
    - Observed change;
    - Where failures sit;
    - Customer mix;
    - Within a cohort;
    - Caution.

    The caution says drift is possible but not confirmed, and that nothing is rolled back without investigation.
- **Bug fixed.** Status pills that already carried an icon showed a second one, as in "! ! Soft breach". A CSS rule now suppresses the duplicate.
- **Verification.**
  - Frontend: 81 tests pass. TypeScript and ESLint are clean.
  - Both dashboards were screenshotted at 1440 px against the scratch copy and inspected. The Metric health table's caption repeated its heading on screen, so it is now hidden visually and kept for screen readers.

### 15.9 Verification and delivery

- **Checks, all on branch `eval-ui-refinement`, pushed as `phase-15-eval-ui-refinement` and opened as pull request #7 (2026-12-07).**
  - Backend: pytest 316 passed, 1 skipped (the opt-in live smoke test).
  - Frontend: Vitest 82 passed in 13 files. TypeScript, ESLint (`src` and `e2e`) and the production build are clean.
  - Browser (offline Playwright): 29 passed, 1 skipped by design, on two viewports. Run twice on a freshly seeded scratch database, against a scratch build on port 5180 and an offline backend on port 8010. The owner's servers on 5173 and 8000 and the demo database were not used.
  - No model calls were made.
- **Bugs found and fixed while verifying.**
  - At 768 px, Banking Agent scrolled sideways by 12 px. The shared conversation card's new one-line preview set a minimum width that a `1fr` column could not shrink below. Collapsed layouts now use `minmax(0, 1fr)`.
  - A P-001 consent block on a tool call showed only under "Technical details". It is now on the step ("The consent check (policy P-001) stopped this call: CODE"). A blocked approval reads "blocked", as recorded. Business-rule blocks already read "Declined by the bank" and are not repeated.
  - The gold dataset said "1 versions in total".
  - Browser tests updated for the redesigned screens. The keyboard test could match the page body before the first Tab landed; it now checks the focused link.
- **Screenshots, inspected.**
  - `artifacts/screenshots/phase15-tab2-trace-evaluation.png`: the imported flawed trace turn by turn, with the evaluation beside it.
  - `phase15-tab2-evidence-link.png`: an evidence link opened. Its turn expands and the cited step is highlighted.
  - `phase15-tab3-annotation-comparison.png`: the review form.
  - `phase15-tab3-comparison-detail.png`: the review beside the automated result.
  - The browser run refreshed these images:
    - `phase3-banking-agent-blocked.png`;
    - `phase7-gold-dataset.png`;
    - `phase8-test-agent-studio.png`;
    - `phase9-live-testing.png`;
    - `phase10-preproduction.png`, now taken from the top of the page;
    - `phase11-production-monitoring.png`.
  - The Phase 1 shell images were kept. On a fresh database they caught the dashboard's first-visit loading message. The Phase 14 set is unchanged, as a record of the earlier screens.
- **Limitations.**
  - Evaluating the 5 executed live runs on the demo database again would call the judge model. They keep their eval-1.0 result, marked as older logic, until the owner chooses to.
  - The illustrative data can be re-evaluated offline from either dashboard.
  - Offline, the judge-scored metrics (relevance, tone, and the judge part of hallucination-free and consistency) have no result. Offline runs are therefore INCOMPLETE, and in Annotation those metrics read "Cannot compare".
  - The older-logic count on the dashboards covers all stored data, not the active filters. The notice says so.
  - After the reveal, the Annotation comparison sits at the bottom of the narrow review column. Moving it under the transcript is listed as a follow-up.
  - Amounts are tied to their subject by keywords and names near them in the same clause. An amount with no clear subject is reported as unverifiable rather than passed, so unusual wording can lower factual accuracy without an agent error.

## Phase 16 — Annotation Consistency Agent (owner's brief, 2026-12-08)

Branch `phase-16-annotation-consistency`, from `main` at `a4ea5e9`. Decisions D-127 to D-130.

### 16.1 Inspection and plan

Before this phase there was one reviewer identity (`demo-reviewer`). The table already allowed one review per conversation and reviewer (`UNIQUE (conversation_id, reviewer_id)`), but every endpoint used the fixed identity, so the reviewer approved their own review on their own. Only the current state of a review was kept, with no history. Reviews did not record the rubric they were made under. Gold approval checked only that the review was submitted at the expected revision.

The plan, as built:
1. Reviewers named on every call, separate rows, revision history, rubric version (migration 0013).
2. A consistency engine apart from the evaluation engine (`backend/app/consistency/`):
   - exact comparison by query;
   - semantic comparison through the existing Gemini provider with its own prompt;
   - a pure calculation;
   - stored runs and results.
3. The gold gate in `gold.approve`, plus the snapshot block.
4. The API (`/api/consistency`, a reviewer on `/api/review`).
5. The new tab, plus the reviewer selector and panels on the Annotation page.
6. Four demonstration scenarios, run through the real pipeline.

The agent's Consistency metric (Phase 5) and evaluator calibration (Phase 7) are not changed.

### 16.2–16.8 What was built

**Database: migration `0013_annotation_consistency.sql`.**
- `annotations.rubric_version`; existing rows are backfilled as `rubric-1.0`, new reviews get `rubric-2.0`.
- `annotation_revisions`, append-only (update and delete triggers abort). It is backfilled with each existing review's state, marked `recorded_before_history`.
- `consistency_configs`, versioned; version 1 holds the defaults.
- `consistency_comparisons`: rules or model, with status compared, unavailable or error. Each row stores the result JSON, an input hash, the model, the prompt version and the configuration version.
- `consistency_runs`, with the trigger, configuration version, fingerprint and model calls.
- `consistency_results`: one row per group and run, holding the status, both scores, the members, findings, observation and comparison IDs.
- `consistency_resolutions`.

**Backend.**
- `app/annotation/reviewers.py`: the three fictional reviewers and the legacy identity.
- `app/annotation/service.py`: the reviewer on every operation, `record_revision`, `revision_history`, and `other_reviews` (hidden until the reviewer's own review is submitted).
- `app/consistency/`:
  - `config.py`: the Pydantic configuration (unknown fields refused), help text for each field, versions.
  - `evidence.py`: material facts, and the evidence package (authoritative evidence, untrusted transcript, untrusted reviewer notes without labels).
  - `comparator.py`: the system prompt `consistency-prompt-1.0`, the prompt builder, Pydantic output models, ID checks, two attempts, and provider errors mapped to unavailable.
  - `engine.py`: candidates, cache, cliques, calculation, observation, runs, summary, group detail, gate, snapshot block, resolution.
  - `demo.py`: the four scenarios.
- `app/annotation/gold.py`: the gate (`ConsistencyBlocked`), revalidation, `annotation_consistency` in the snapshot, `approved_by` set to the approving reviewer.
- `app/api/review.py`: a `reviewer` parameter on every route, `GET /api/review/reviewers`, and the case's `consistency` and `other_reviews`. Submission runs the check for that conversation; reopening reruns it without model calls; approval returns `409 CONSISTENCY_BLOCKED` with reasons.
- `app/api/consistency.py`:
  - `GET /api/consistency` (`?status=`);
  - `GET /api/consistency/groups/{id}`;
  - `GET` and `PUT /api/consistency/config`;
  - `POST /api/consistency/run`;
  - `POST /api/consistency/seed`;
  - `POST /api/consistency/groups/{id}/resolve`.
- The demo reset also holds the consistency locks.

**Frontend.**
- New tab 4, "Annotation Consistency" (`AnnotationConsistencyPage.tsx`, `api/consistency.ts`), with:
  - the three concepts;
  - a summary (six figures);
  - actions ("Acting as", run the check, add the demonstration groups, an outdated-results notice);
  - the configuration, with help on each field, advanced settings collapsed, and saves as new versions;
  - the groups table with status filters, conflicts first;
  - the group view:
    - a comparison at a glance;
    - the observation and findings;
    - reviewer cards side by side, with the differing ones marked;
    - why the conversations were compared;
    - the conversations, with cited messages and tool evidence;
    - the resolution form, the resolution history and the not-grouped pairs;
    - the audit trail and the raw JSON.
- Annotation & Gold:
  - a "Reviewing as" selector;
  - the queue shows "Your review" and how many reviews were submitted;
  - an "Agreement with other reviewers" panel;
  - an "Other reviewers" panel, with ratings hidden until the reviewer submits;
  - when approval is blocked, the reason and a link to the new tab.
- The later tabs move one place down the sidebar (5 to 8). Their pages are unchanged.

**Demonstration scenarios** (seeded on request, labelled `seeded_illustrative: annotation consistency demonstration`). Each conversation is produced by the real Banking Agent service with the scripted provider, then reviewed by fictional reviewers. The real pipeline then checks it; no verdict is stored by the seed.
1. Checking balance: Avery Pass, Blake Fail on factual accuracy. Same conversation, so Inconsistent, 50%.
2. $500 and $300 card payments, each with a valid approval: Avery passes policy compliance, Blake fails it. Similar conversations, so the model is needed.
3. Two dismissive replies to a dispute: Avery and Casey both fail tone with score 2. Similar conversations.
4. A $200 card payment: Avery and Casey both pass. Same conversation, so Consistent.

An authorized and an unauthorized payment are never paired (unit test).

### Verification

All offline, with no model calls. No live Gemini call was made in this phase.

**Backend.** 344 passed, 1 skipped (the opt-in live test). That is 28 more than before:
- `tests/unit/test_consistency.py`: 25 tests from 20 functions;
- `tests/integration/test_consistency_api.py`: 3 tests.

They cover:
- separate rows per reviewer, no overwriting, and hidden ratings;
- append-only history;
- the score formula for 2 and 3 reviewers;
- a Pass vs Fail conflict at any threshold;
- Pending, and one vote per reviewer;
- score gaps and severity;
- cliques without chaining;
- exact comparison without a model;
- semantic grouping with a scripted model double: 2 calls, then reuse from the cache, and no labels in the prompt;
- rules excluding an unauthorized payment with no model call;
- "not comparable" from the model;
- error and unavailable with no score;
- rejection of unknown or one-sided evidence IDs;
- the gate blocking and passing, through the service and through a direct API call;
- Pending and Unavailable blocking;
- revalidation of outdated results, including after a configuration change;
- reconcile, then Resolved, then approval;
- returning reviews for correction, then Resolved after resubmission;
- configuration versions and validation;
- the demonstration data run through the real pipeline.

Existing tests were adjusted only where the new rule applies:
- Gold approval now needs an agreeing second review, so the gold test helpers submit one.
- The schema version is 13.
- The 0009 upgrade test inserts its pre-0013 rows directly.

**Offline probe** on a scratch database, after seeding and one run: 32 groups.
- 15 Consistent.
- 1 Inconsistent: scenario 1, factual accuracy, 50%.
- 16 Unavailable: the pairs in scenarios 2 and 3, 8 metrics each, with no model configured.

After a reconciliation to Pass (Casey), the group was Resolved at 100%. Blake's review gained revision 3, "adjudicated", and revision 2 (Fail) stayed in the history.

**Frontend.** Typecheck, lint and build are clean. Vitest: 89 tests in 14 files pass. New ones:
- `AnnotationConsistencyPage.test.tsx`, 5 tests:
  - the concepts and the summary;
  - the filters;
  - a conflict side by side, then a resolution request with the expected body;
  - an Unavailable group with no score;
  - configuration saving and advanced settings.
- Two Annotation page tests:
  - switching reviewer reloads that reviewer's case, with other reviewers' ratings hidden;
  - a blocked approval shows the reason and the link.

**Browser** (offline backend on a scratch database, served on ports 8010 and 5180): 31 passed, 1 skipped by design (the layout test runs on one viewport only). Changes:
- `annotation-consistency.spec.ts` is new: it adds the demonstration groups, opens the conflict side by side, and records a resolution as Casey (desktop project; a rerun finds it already resolved). It also checks that an Unavailable group shows no score.
- `gold.spec.ts`: Blake submits first, then Avery submits and approves.
- The shell and accessibility specs include the eighth tab. The form-label check covers the new configuration with its advanced settings open.

The suite was run twice on the same database, which exercised both the resolve path and the already-resolved path.

**Found while checking the screenshots, and fixed:**
- The configuration showed the raw ID `system-defaults`.
- The groups table and the observations called the agent metric just "Consistency". It is now "Consistency (agent metric)" on these screens.
- An Unavailable group said "needs at least two independent reviewers; 2 so far". It now says "not measured: the comparison could not be made".

**Screenshots** (`artifacts/screenshots/`, offline, fresh scratch database):
- `phase16-consistency-overview.png`
- `phase16-consistency-conflict.png`
- `phase16-consistency-side-by-side.png`
- `phase16-consistency-resolution-form.png`
- `phase16-consistency-resolved.png`
- `phase16-consistency-unavailable.png`
- `phase16-consistency-config.png`
- `phase16-annotation-reviewer-selector.png`

The browser run also refreshed `phase3-banking-agent-blocked.png`, `phase7-gold-dataset.png`, `phase8-test-agent-studio.png`, `phase9-live-testing.png`, `phase10-preproduction.png` and `phase11-production-monitoring.png`. Their pages are unchanged; the sidebar now lists eight tabs. The Phase 1 shell images were kept: on a fresh database they caught the dashboard's first-visit loading message.

**Not verified: live semantic comparison.** Scenarios 2 and 3 need the model. On a fresh database that is about 2 calls (one per pair, more only if an answer fails validation). It waits for the owner's go-ahead. Until then those groups show Unavailable, and the gate blocks their reviews.

### Limitations

- Drift between two conversations that each have enough reviewers of their own is not checked by the model (D-127).
- In a same-conversation group, contradictory reasons behind the same rating are not examined by the model.
- There is no sign-in. Anyone can act as any reviewer, a reviewer in the group can record its resolution, and reviewers approve their own agreed reviews (simplified workflow).
- Reviews made before this phase (`rubric-1.0`) are compared only with each other. An approved one keeps its gold record. Any save or resubmission records the review under `rubric-2.0`, so a new approval needs the review resubmitted and an agreeing `rubric-2.0` review from another reviewer.
- Each run recomputes every group. That is fine at demo scale (a few hundred reviews), but a larger dataset would need incremental runs.
- The similarity estimate is the model's judgement and is shown as such. It never enters the agreement score.
