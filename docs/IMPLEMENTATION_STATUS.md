# Implementation Status

Legend: `NOT_STARTED` | `IN_PROGRESS` | `VERIFIED` | `BLOCKED`

Live-verification blockers are recorded as BLOCKED, never VERIFIED. See `docs/IMPLEMENTATION_PLAN.md` section 6.

| Phase | Title | Status | Live key needed | Evidence |
|---|---|---|---|---|
| 0 | Repository discovery, requirements, plan | VERIFIED | No | Plan, decisions and this log created. Baseline not applicable (no project). |
| 1 | Project foundation and UI design | VERIFIED | No | Backend pytest 8 passed; frontend typecheck, lint, Vitest 7 passed, build OK; Playwright 6 passed (2 viewports); screenshots inspected in `artifacts/screenshots/`. |
| 2 | Deterministic banking environment and tools | VERIFIED | No | Backend pytest: 34 passed (incl. 26 new domain tests). Full suite run once; 3 test expectations corrected, re-run green. |
| 3 | Agent 1 chatbot (Tab 1) | PARTIAL: offline VERIFIED; live balance question passed; live payment approval not yet run | Smoke test | Built and tested offline (backend 71 passed, Vitest 9 passed, E2E 1 passed). Live smoke test BLOCKED: no LLM_API_KEY. |
| 4 | Observability and tool trajectories (Tab 2a) | VERIFIED (offline) | No | Backend pytest 85 passed; Vitest 13 passed; typecheck and lint exit 0. Browser E2E for Tab 2 not run. |
| 5 | Hybrid evaluation engine (Tab 2b) | VERIFIED (offline); judge live check BLOCKED | Judge smoke test | Backend 101 of 102 passed on the full run, 1 failing test fixed and rerun (17 of 17 evaluation tests pass); Vitest 16 passed; typecheck and lint exit 0. Live judge check needs LLM_API_KEY. |
| 6 | Human annotation workspace (Tab 3a) | VERIFIED (offline) | No | Backend: 13 review tests passed; full suite 115 passed with 3 migration expectations corrected (then 30 passed on those files). Frontend: review page tests 3 passed; typecheck and lint exit 0. Browser E2E not run. |
| 7 | Gold dataset (Tab 3b) | NOT_STARTED | No | — |
| 8 | Agent 2: Test Agent Studio (Tab 4) | NOT_STARTED | No | — |
| 9 | Live testing and bounded batch (Tab 5) | NOT_STARTED | Yes | — |
| 10 | Pre-production readiness (Tab 6) | NOT_STARTED | No | — |
| 11 | Simulated production monitoring (Tab 7) | NOT_STARTED | No | — |
| 12 | End-to-end integration and polish | NOT_STARTED | Optional | — |
| 13 | Testing, security, performance | NOT_STARTED | Opt-in | — |
| 14 | Final delivery and documentation | NOT_STARTED | Evidence only | — |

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
Status: PARTIAL. Offline verified. Live: one balance question passed through the real model and tool; a payment approval has not been run live.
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
Remaining blockers and next action: B-001 (no API key) and B-003 (model ID not confirmed). Next: add the key to `.env`, confirm the model ID, run one bounded live smoke conversation, record the evidence here, then move to Phase 4.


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
Remaining blockers and next action: live judge smoke test (BLOCKED: needs `LLM_API_KEY`). Together with the Phase 3 live smoke test, this is the first run against the real model. Next: Phase 6, human annotation workspace (Tab 3a).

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
- Browser E2E of the review page: NOT RUN.
Known gaps: one reviewer only (`demo-reviewer`); no separate calibration (Phase 7); the seeded cases are offline, not live runs.
Remaining blockers and next action: live checks still open (payment approval and judge). Next: Phase 7, gold dataset (after your confirmation of Phase 6).



## Phase 7 — Gold dataset creation and use (Tab 3, part B)
Status: NOT_STARTED

## Phase 8 — Agent 2: Synthetic Customer Studio (Tab 4)
Status: NOT_STARTED

## Phase 9 — Live agent-to-agent testing and bounded batch (Tab 5)
Status: NOT_STARTED

## Phase 10 — Pre-production readiness dashboard (Tab 6)
Status: NOT_STARTED

## Phase 11 — Simulated production monitoring (Tab 7)
Status: NOT_STARTED

## Phase 12 — End-to-end integration and product polish
Status: NOT_STARTED

## Phase 13 — Testing, security, performance and optimization
Status: NOT_STARTED

## Phase 14 — Final delivery, documentation and demonstration rehearsal
Status: NOT_STARTED
