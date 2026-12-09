# Phase Tracker

A one-page checklist of every phase: each sub-task from the build prompt, ticked when it is done.
Detailed evidence (commands, test counts, conversation IDs) is in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). Design choices are in [DECISIONS.md](DECISIONS.md). Requirements come from [AGENT_EVALUATION_BUILD_PROMPT.md](../AGENT_EVALUATION_BUILD_PROMPT.md).

**Last updated:** 2026-12-08
**Branch:** `phase-16-annotation-consistency` (main merged in at `75b10f9`, which holds PRs #5 to #8)
**Live model:** `gemini-3.5-flash-lite` (free tier: a daily quota and a per-minute limit, see D-071; verified live on 2026-12-06)

Legend: ✅ Done · 🟡 Done with open items · 🔄 In progress · ⬜ Not started · ⛔ Blocked
Checklist: `[x]` done · `[ ]` pending. "→ Phase N" says where a pending item is planned.

## Overview

| Phase | Title | Tab | Status | Sub-tasks done | Depends on | Live key |
|---|---|---|---|---|---|---|
| 0 | Discovery, requirements and plan | — | ✅ Done | 12 / 12 | — | No |
| 1 | Project foundation and UI shell | All | 🟡 Optional: Node upgrade | 26 / 27 | 0 | No |
| 2 | Deterministic banking environment and tools | — | ✅ Done | 35 / 35 | 1 | No |
| 3 | Agent 1: banking chatbot | 1 | 🟡 Optional: account summary | 37 / 38 | 2 | Smoke test |
| 4 | Observability and traces | 2 | ✅ Done | 22 / 22 | 3 | No |
| 5 | Hybrid evaluation engine | 2 | 🟡 Stretch only | 46 / 48 | 4 | Judge smoke test |
| 6 | Human annotation workspace | 3 | ✅ Done | 30 / 30 | 5 | No |
| 7 | Gold dataset | 3 | ✅ Done | 35 / 35 | 6 | No |
| 8 | Agent 2: Test Agent Studio | 5 | ✅ Done | 32 / 32 | 1, 3 | Runtime check |
| 9 | Live agent-to-agent testing and batch | 6 | 🟡 Owner: quota check | 40 / 41 | 3, 5, 8 | Yes |
| 10 | Pre-production readiness dashboard | 7 | ✅ Done | 38 / 38 | 5, 7 | No |
| 11 | Simulated production monitoring | 8 | ✅ Done | 32 / 32 | 5, 7 | No |
| 12 | End-to-end integration and polish | All | ✅ Done | 46 / 46 | 1–11 | Optional |
| 13 | Testing, security and performance | — | ✅ Done | 36 / 36 | 12 | Opt-in |
| 14 | Final delivery and documentation | — | ✅ Done | 24 / 24 | 13 | No |
| 15 | Evaluation accuracy and UI/UX refinement | All | ✅ Done | 66 / 66 | 5–14 | Judge reruns (owner's go-ahead) |
| 16 | Annotation Consistency Agent | 4 (new), 3 | 🟡 Owner: live check | 49 / 50 | 6, 7, 15 | Semantic comparisons (owner's go-ahead) |

**Progress:** phases 0–14 built; Phase 15 (the owner's refinement brief, added 2026-12-07) is built and verified offline and pushed as branch `phase-15-eval-ui-refinement`, pull request #7 (2026-12-07): evaluation logic eval-2.0, all seven screens refined, browser suite 29 passed (1 skipped by design). Phase 14 is verified offline: documentation, data dictionary, demo script, final screenshots, the final browser run (29 passed, 1 skipped by design) and the clean-clone rehearsal are done. Phases 12 and 13 closed with their live checks on 2026-12-06 (smoke test, five flows, live chat → gold). Phase 16 (the Annotation Consistency Agent, added 2026-12-08) is built and verified offline on branch `phase-16-annotation-consistency`, pull request #9: backend 344 passed (1 skipped), frontend 89, browser suite 31 passed (1 skipped by design). It also closes Phase 6's multiple-reviewers item. 606 of 612 sub-tasks done (99%). Open: the owner's live check of the semantic comparison (Phase 16), and 5 optional, stretch or owner items: the Node upgrade (Phase 1), a compact account summary (Phase 3), judge confidence and a separate judge model (Phase 5) and the owner's quota check (Phase 9).

**Order:** 9 (chosen by the owner) → 10 → 11 → 12 → 13 → 14, all done. Since Phase 16 the tabs are numbered 1–8: Annotation Consistency is tab 4, and the later tabs moved down one place. Phases 10 and 11 need no live model. Phase 9 needs the most model calls, so it comes after the offline phases.

---

## Working rules (how this file is kept up to date)
This file is the single place to see what is done and what is not. Every piece of work follows these rules:

1. **Add before starting.** Before any work begins, it is added as an unticked task under "Current work". Work that belongs to a phase is also found (or added) in that phase's checklist below.
2. **Tick when done, in the same change.** A task is ticked in the same change that completes it, never later. The overview row, sub-task count, progress line and "Last updated" are refreshed at the same time.
3. **Done means verified.** A task is ticked only when it works and its tests pass. Partial work stays unticked, with a note on what is left.
4. **Record unplanned work.** Bugs or extra work found along the way are added as new tasks, not done silently.
5. **Move finished work to the log.** When a "Current work" task is done, it moves to the "Work log" with its date.
6. **Evidence goes elsewhere.** Commands, test counts and IDs go in `IMPLEMENTATION_STATUS.md`; decisions go in `DECISIONS.md`. This file only tracks tasks.

## Current work
**Now:** Phase 16 and the later UI changes are in pull request #9 (branch `phase-16-annotation-consistency`), awaiting review.
**Next:** the owner's review of Phase 16, then a pull request with the owner's go-ahead; the live check below; the owner's decisions below; optional stretch items.

- [ ] Owner's decision: stored conversations still contain "Meridian" (the old greeting and prompt, 742 of 744 conversations in the demo database, 3 gold records). Keep them as recorded, reset the demo data, or rewrite only the stored greeting text (gold records are never rewritten)
- [ ] Owner: a Chase logo in place of "AQ" needs the official logo file from the owner; it is not redrawn here (trademark)
- [ ] PR #8 changed screen wording without updating its tests: 14 frontend tests and some browser tests (API status text, Banking Agent scenario selector) now fail on `main` as well. Fix the tests (owner's go-ahead)
- [ ] Owner: the semantic comparisons call Gemini (one call per pair of comparable conversations). Live verification of the four demonstration groups needs the owner's go-ahead (about 2 calls on a fresh database: demonstrations 2 and 3)

- [ ] Annotation: after the reveal, the comparison sits at the bottom of the narrow review column, so the rest of the page is empty when scrolled to it. Consider showing it under the transcript (layout only; the owner's call)
- [ ] Owner: evaluating the executed live runs again with eval-2.0 calls the judge model (5 runs on the demo database); the illustrative data can be re-evaluated offline from either dashboard

- [ ] Owner's decision: the assistant chose the funding account itself when the customer did not name one (rule 3 says to ask). Consent stayed valid, because the approval showed the account. The automated evaluation passed it; the human review failed tool trajectory, minor (`GOLD-58C9C06F04`). A fix is a stricter prompt or a tool-level check, plus a live recheck
- [ ] Owner's decision: in the dispute flow the assistant described the dispute process in general terms ("a temporary credit may be applied") with no tool behind it; the judge passed it. Decide whether the prompt should forbid process claims that no tool supports

- [x] Annotation review form hard to read (owner's manual testing 2026-12-07, `CONV-BDE190582D`): every pass / fail / N/A choice sat on its own line with no gap between metrics, and the tool steps listed each call twice ("started", "completed") plus a bare "execute_payment · passed"
  - [x] Each metric on one row with its choices side by side, separated from the next (a broad style rule had removed the row layout and the dividing lines)
  - [x] One line per tool call with its result; the approval and the P-001 check named in words
  - [x] Tests; browser check on a copy of the demo database
  - [x] Pull request: merged with PR #7 (2026-12-08)
- [x] Annotation: the automated result and the reviewer's form were not told apart, and the score gave no guidance (owner's manual testing 2026-12-07). The judge scored `CONV-BDE190582D` 5 and 5 with reasons, but the page showed only "pass"
  - [x] Automated result labelled as such, below the form, with each metric's judge score and reason (D-123)
  - [x] The reviewer's form headed "Your review", saying why it is filled in
  - [x] Score chosen from 1 to 5 with what each step means; it sets Pass (4–5) or Fail (1–3), so the two cannot disagree
  - [x] Tests; browser check on a copy of the demo database
  - [x] Pull request: merged with PR #7 (2026-12-08)
- [ ] Owner: manual testing of the BUG-001, BUG-002 and BUG-003 fixes (restart the backend first; the frontend dev server picks up its changes by itself)


- [ ] Owner: check the Flash-Lite daily quota in AI Studio (the owner chose to go ahead 2026-12-06; about 17 calls in under 2 minutes hit a per-minute rate limit, so live scripts now pause 20 s between messages)

- [ ] Phase 1: Node upgrade 22.11.0 → 22.23.5 via winget (first attempt ended without installing; a second attempt is still waiting with no output, most likely on the Windows permission prompt; `node --version` is still 22.11.0 on 2026-12-06, after PR #3). Optional: the clean-clone rehearsal passed on 22.11.0 with only the expected EBADENGINE warning

## Work log
Finished tasks, newest first.

**2026-12-08**
- [x] Phase 16 and the later UI changes pushed as branch `phase-16-annotation-consistency`, pull request #9 (owner's go-ahead)
- [x] Banking Agent chat looked machine-made (owner, 2026-12-08, compared with a real bank chat): restyled like a bank chat window (D-132)
  - [x] Header with the assistant's name and End chat; picture, name and time above each assistant message, grouped when several come in a row; the customer's message on the right with the time under it; rounded message box with a round send button
  - [x] Suggested replies: five common questions under the greeting, Yes / No while an approval waits
  - [x] Markdown leftovers (`, \*, **) removed from displayed replies; masked account numbers shown as "(...4821)"; stored text unchanged
  - [x] Reply style in the prompt (prompt-1.5): brief, no filler, accounts as "name (...1234)", lists only for three or more items
  - [x] Tests; browser check in both themes on a copy of the demo database
- [x] Live Testing opened on the last run viewed and replayed it message by message, which looked like a test running now (owner, 2026-12-08). The tab now always opens clean ("No run selected"); a batch still running is still shown; an earlier run picked from Recent batches is shown in full at once, with no replay. The "saved run" notice tried first was removed at the owner's request
  - [x] Tests; browser check on a scratch database
- [x] Main (PR #8, UI demo polish) merged into the Phase 16 branch; both sides of the stylesheet conflict kept
- [x] The assistant is called "Chase Agent" in every chat transcript (one constant, `AGENT_NAME`); the tab is still "Banking Agent" (D-131)
- [x] "Meridian" removed from the screens, the assistant's prompt (prompt-1.4) and the test customer's prompt; stored conversations unchanged (D-131)
- [x] Colours: the violet chat theme from PR #8 replaced by the earlier white and blue; light and dark themes for the whole window, following the system setting by default, with an Auto / Light / Dark switch in the header (D-131)
  - [x] Colours moved to tokens, dark values chosen separately and checked for contrast; link colour per theme
  - [x] Test for the switch; screenshots of four tabs in both themes checked
- [x] Phase 16: Annotation Consistency Agent (owner's brief), branch `phase-16-annotation-consistency` (D-127 to D-130)
  - [x] 16.1–16.2 inspection; three fictional reviewers, separate reviews, hidden ratings, append-only history, rubric version (migration 0013)
  - [x] 16.3–16.4 the Consistency Agent: exact comparison, rule filter, semantic comparison with its own prompt, the calculation and statuses
  - [x] 16.5–16.8 resolution, the gold gate, four demonstration scenarios, the API
  - [x] 16.9 the Annotation Consistency tab (tab 4) and the Annotation page changes
  - [x] 16.10 verification offline (backend 344 passed, 1 skipped; frontend 89; browser suite 31 passed, 1 skipped, on a scratch database at ports 5180 and 8010), screenshots, documentation
- [x] Pull requests #5 (BUG-003), #6 (Production Monitoring window) and #7 (Phase 15, with the Annotation form layout and the reviewer-vs-automated separation) merged into `main` by the owner

**2026-12-07**
- [x] Phase 15: evaluation accuracy and UI/UX refinement (owner's brief), 66 tasks, branch `phase-15-eval-ui-refinement` (D-124, D-125, D-126)
  - [x] 15.1–15.4 evaluation engine eval-2.0, judge rubric-2.0, re-evaluation of the illustrative data, dashboard calculations and insights
  - [x] 15.5–15.6 shared components and the Trace & Evaluation redesign; Annotation & Gold comparison
  - [x] 15.7 Test Agent Studio and Live Testing
  - [x] 15.8 Pre-production and Production Monitoring
  - [x] 15.9 verification (backend 316 passed, 1 skipped; frontend 82; browser suite 29 passed, 1 skipped, on a scratch database at ports 5180 and 8010, so the owner's servers were not touched), screenshots, documentation
- [x] Browser test suite after the BUG-002 change: run with Phase 15 on the same branch, all passed
- [x] Production Monitoring current window (owner's request): only the last 7 or 14 days could be chosen (D-122)
  - [x] Presets: last 7, 14 and 21 days, and "All days" (an overview with no baseline comparison)
  - [x] Custom range: any from and to dates inside the data; the baseline is shortened so it never overlaps, and the page says so
  - [x] Failure lists and alerts follow the chosen window; the address keeps the choice
  - [x] Tests; browser check on a copy of the demo database (no model calls); pull request
- [x] BUG-003 (owner's manual testing): leaving Live Testing during a run and coming back through the sidebar showed "No run selected", so the run looked stopped; it had finished on the server (`RUN-BB4BA88ADB`, PASS). The page lost its `?batch=&run=` selection; Trace & Evaluation and Annotation lost theirs the same way
  - [x] Sidebar links return to where each tab was left in this browser tab; Reset demo data forgets them (D-121)
  - [x] Live Testing opened with nothing selected shows the newest batch that is still running
  - [x] Tests; browser check on a copy of the demo database (offline replay, no model calls)
- [x] Found in the owner's manual testing of BUG-002: history entries all read "Transaction inquiry" plus an ID, and greeting-only chats looked "Active", so empty chats were mistaken for lost ones. Each entry now shows the customer's first message, and greeting-only chats say "Not started"; tests; checked in a browser on a copy of the demo database
- [x] PR #4 (`tracker-after-pr3`: tracker after PR #3, the start-command fix and smoke test, the live checks, the tracker refresh, BUG-001 and BUG-002, the history preview) merged into `main` (`7623dd1`). BUG-003 was pushed to that branch after the merge, so it goes in its own pull request from `bug-003-tab-memory`
- [x] BUG-001 (owner's manual testing, `CONV-4B418735A0`): after the model asked for two tools at once, the next model call failed as `PROVIDER_UNAVAILABLE`
  - [x] Real error found live: `400 INVALID_ARGUMENT`, "Function call is missing a thought_signature" (only the first call of a parallel step carries one)
  - [x] A step's tool calls go back as one model turn, in order, and their results as one turn (D-119)
  - [x] Provider errors classified by HTTP status (`invalid_request`, `auth_failed` are not retried); sanitized cause in the server log; provider status in the trace
  - [x] A failed model call says "technical problem … nothing was changed", not "rephrase"
  - [x] Tests; live smoke check (3 model calls): three searches in one step, then a correct "none found" answer
- [x] BUG-002 (owner's manual testing): leaving Tab 1 and coming back showed an empty screen
  - [x] Open conversation kept in the URL and local storage and reloaded from the backend after tab changes and refreshes (D-120)
  - [x] Conversation history in Tab 1: active chats continue, ended ones open read-only; a new chat deletes nothing
  - [x] "Resume in Banking Agent" / "Open in Banking Agent" in Trace & Evaluation
  - [x] Restore only reads; a reply still in flight is waited for, so nothing is sent twice
  - [x] Tests; browser smoke check on a separate backend and scratch database (one payment, no duplicates)

**2026-12-06**
- [x] Tracker: nine items carried to Phases 12 and 13 ticked where those phases finished them; branch, model and order lines brought up to date
- [x] Phase 12 live checks (owner's go-ahead): five flows, 5 customer messages each, all evaluated PASS; card payment typed into the Tab 1 screen, then evaluation, human review and gold (`GOLD-58C9C06F04`, human Fail minor vs automated PASS); prompt-1.2; about 61 model calls
- [x] Phase 13 live smoke test written and passed (6 model calls; the key reached no response, log, output or stored row)
- [x] Found while running the app by hand: in PowerShell, the README's `npm run dev -- --host 127.0.0.1` loses the `--`, so Vite read `127.0.0.1` as the folder to serve and every page was 404. README, troubleshooting and demo script now use plain `npm run dev` and <http://localhost:5173> (the browser tests start Vite through a shell and were not affected)
- [x] Tracker brought in line with PR #3: the two finished Phase 14 tasks removed from Current work, sub-task count restored to the progress line (471 of 493)
- [x] Phase 14 closed offline (PR #3, `phase-14-enhancements`, merged into `main`): rehearsal from a fresh clone of `main` using only the README (install, start, backend 266, typecheck, lint, build, Vitest, browser 29 passed and 1 skipped by design, no model calls); final browser run recorded in the status log
- [x] PR #2 (`agentiq-phases-7-14`, Phases 7–14) merged into `main`
- [x] Commit of Phases 7–14 (author `kaajalkrish`, GitHub private email, set for this repository only), pushed as branch `agentiq-phases-7-14` with a pull request into `main`
- [x] Phase 14: README rewritten (prerequisites, install, migrations and seeding, settings, ports, offline vs live, testing, troubleshooting, limitations); `docs/DATA_DICTIONARY.md` and `docs/DEMO_SCRIPT.md` written; status log, decisions (D-115, D-116) and plan updated
- [x] Phase 14 and Phase 12: final screenshots of every tab and the key paths (12, inspected); 5 issues found and fixed (Tab 2 metric layout, raw codes on three screens, Tab 5 stale batch count, PowerShell offline switch `LLM_OFFLINE`, offline `.env.example`); backend 266, frontend 61 unit, typecheck, lint, build
- [x] Phase 13: performance measured on 708 conversations: API 6–121 ms, tabs 0.2–0.6 s, first dashboard builds 8–10 s; one full-table scan indexed (migration 0011)
- [x] Phase 13: failure cases mapped to tests; added: a tool that raises becomes a recorded TOOL_ERROR instead of an HTTP 500
- [x] Phase 13: security review: keys, tool allowlist, request validation, consent binding, prompt injection, safe rendering, parameterised SQL, isolation, redaction, idempotency and cancellation each mapped to tests; added hostile-input, key-leak, safe-rendering and fresh-conversation tests
- [x] Phase 13: full test run: backend 265, frontend 59 unit, 29 browser, typecheck, lint, build, `git diff --check`
- [x] Watch item closed: Vitest load failures not reproduced; Vitest now keeps its own cache
- [x] Watch item closed: the intermittent `test_only_the_shown_proposal_stays_pending` failure was a redaction bug (IDs masked as card numbers); fixed
- [x] Phase 12: streaming decided (D-114): no token streaming; the message shows at once with "Assistant is replying…"; Tab 1 End conversation; transcript scrolls in its own box
- [x] Phase 12: accessibility and responsive pass: one h1, no skipped headings and no sideways scrolling on every tab at 1024 and 768 px (new browser test); keyboard and label checks still pass
- [x] Phase 12: connected-path browser tests (historical trace → evaluation → review; offline run → trace → evaluation; production alert → trace → review), each failing on any console error or failed request; 28 browser tests pass on a fresh database
- [x] Phase 12: demo reset with confirmation (D-113), with API and dialog tests; checked in the browser (focus, trap, reset, re-seed)
- [x] Phase 12: robustness: invalid IDs, missing records, API down, empty database, backend restart. Failures read "Could not reach the API…" instead of a status code, and every load error offers Try again (checked in the browser: API stopped, restarted, Try again restored the tab)
- [x] Fixed (found): gold records now cite the prompt version each conversation ran with (recorded in its opening trace event; older ones are prompt-1.0)
- [x] Phase 12: Tab 1 approval panel shows amount, from, to and expiry from the database; the tool-call list shows only the last reply's calls (backend 257, frontend 53 unit, 22 browser)
- [x] Fixed (found): Tab 3 titled completed runs with the raw scenario ID; now "Completed run: Card payment" (scenario names shared in the backend and frontend)
- [x] Phase 12: the 8 audit findings fixed: Tab 1 model label and up-front blocker; Tabs 2 and 3 tags; unknown IDs on Tabs 2–4; Reset filters on Tabs 6 and 7
- [x] Phase 12: provenance: one shared label helper; source labels in the Tab 2 and Tab 3 headers; each conversation tagged (live chat, offline fixture, live or offline test run, illustrative seeded, historical flawed trace); the trace says where it came from; seeded review cases closed
- [x] Phase 12: audit every tab in the browser (screenshots, console and network errors) and list what to fix (8 findings, listed under Phase 12)
- [x] Phase 11 complete: backend 253, frontend 46 unit, 22 browser, typecheck, lint, build
- [x] Phase 11: browser test (both viewports), screenshot inspected at 1440 and 1280, docs (D-105 to D-110) and tracker
- [x] Phase 11: Tab 7 page: filters in the URL, windows compared, KPIs, time series with threshold lines (hover, keyboard, table), cohort and scenario comparison, alerts with next steps and failure lists
- [x] Phase 11: monitoring logic and API (windows, comparability, 7-day series, within-cohort comparison, mix-adjusted rate, alerts, drill-down) with 12 unit and 7 API tests
- [x] Phase 11: 30-day simulated production dataset (385 conversations) through the real agent and evaluator, with planned changes
- [x] Fixed (found): Tabs 4 and 5 showed no title while loading or after a load error
- [x] Fixed (found): a Phase 1 shell test asserted nothing; the placeholder screen is removed now that every tab is built
- [x] Phase 10 complete: backend 234, frontend 39 unit, 20 browser, typecheck, lint, build
- [x] Phase 10: Tab 6 page: filters in the URL, readiness with reasons, KPIs, metric comparison (dot plot and table), scenario bars, failure reasons that open the trace and review
- [x] Phase 10: readiness logic and API (thresholds, bands, readiness order, comparison, drill-down) with 18 unit and 7 API tests
- [x] Phase 10: illustrative pre-production dataset: 320 conversations through the real agent and evaluator; each planted defect found on its metric
- [x] Phase 10: migration 0010 (`analytics_cases`); live test runs join the executed source
- [x] Fixed (found): SQLite WAL mode; 320 conversations in 3.5 s instead of 40 s
- [x] Phase 9 complete except the owner's quota check: backend 209, frontend 34 unit, 18 browser, typecheck, lint
- [x] Phase 9: two bounded live runs (Agent 2 ↔ Agent 1, `gemini-3.5-flash-lite`): both PASS by the live judge, 3 exchanges, 8 model calls each
- [x] Phase 9: fixed (found, live): tool steps were streamed after the reply that used them
- [x] Phase 9: fixed (found, browser test): the live stream crashed part way through a run (SQLite connection used on another thread)
- [x] Phase 9: fixed (found): a run could read as finished before its last event was saved
- [x] Phase 9: fixed (found, screenshot): a reload after starting a batch lost the chosen test customer
- [x] Phase 9: Tab 5 page: run setup with version and mode, live run view, batch progress, Stop, links to trace and review
- [x] Phase 8: a saved version is chosen for a run in Tab 5 ("Use in Live Testing" link, or the Version list)
- [x] Phase 4: test that a stopped run leaves a complete trace marked cancelled

**2026-12-05**
- [x] Phase 8 complete except config selection in Tab 5 (→ Phase 9): backend 185, frontend 29 unit, 16 browser, typecheck, lint, build
- [x] Phase 8: live checks: 5 model calls (customer turns and the sample endpoint) with `gemini-3.5-flash-lite`
- [x] Phase 8: fixed (found): a reload after saving could overwrite edits; the form spilled into the preview column
- [x] Phase 8: fixed (found, live): the customer said yes and claimed done at once; prompt 1.1 and the harness rule
- [x] Phase 8: Tab 4 page: saved list, presets, form, live preview of the exact instructions, versions, duplicate, sample
- [x] Phase 8: backend: migration 0008, validation, versioned store, Agent 2 runtime and Gemini adapter, API (38 tests)
- [x] Phase 7 complete: all checks pass (backend 147, frontend 23 unit, 14 browser, typecheck, lint, build)
- [x] Phase 7: fixed (found): the review form lost its "submitted"/"approved" message when it reloaded after the action
- [x] Phase 7: fixed (found): two Tab 3 page loads seeding an empty database at once returned HTTP 500 (UNIQUE `case_key`)
- [x] Phase 7: browser test of rate → submit → approve → gold dataset on both viewports; gold filters checked for labels
- [x] Phase 7: gold dataset view: totals, filters, records table, record detail, JSONL export, calibration with N/A
- [x] Phase 7: approve action in the review workspace, labelled as the simplified workflow; approved status and count
- [x] Phase 7: backend: migration 0007, approval, immutable versioned gold records, listing, export, calibration (18 tests)
- [x] Phase 1: frontend checks after the fix: typecheck, lint, 19 unit tests, build, 12 browser tests all pass
- [x] Phase 1: removed the "Tab N" label from placeholder pages (found task, D-061)
- [x] Phase 1: added `e2e/accessibility.spec.ts`: keyboard-only tab navigation with visible focus, and labels on every form control (with a self-check)
- [x] Phase 1: re-ran the shell browser tests: 8 of 8 passed before the new tests
- [x] Phase 1: installed the Playwright browser (Chromium)
- [x] Added a pointer to this tracker at the top of `IMPLEMENTATION_STATUS.md`
- [x] Added working rules, current work and this work log to the tracker
- [x] Expanded every phase into a full sub-task checklist; ticked completed items after checking the code
- [x] Created `docs/PHASE_TRACKER.md` and linked it from the README
- [x] Created branch `agentiq-phases-7-14` from `main`
- [x] Switched the project model to `gemini-3.5-flash-lite` (D-071)
- [x] Recorded live evidence and decisions D-067 to D-071 in the status log, decisions, plan and README
- [x] Live payment flow with approval passed end to end; live judge PASS, 8 of 8 (Flash-Lite)
- [x] Backend tests: 128 passed (10 new)
- [x] Fixed: no tool exposed card IDs; `list_accounts` now lists credit cards (D-070)
- [x] Added: HTTP 429 reported as `PROVIDER_RATE_LIMITED`, not retried (D-069)
- [x] Fixed: model timeouts; bounded retries, 30 s per call, 90 s per turn (D-068)
- [x] Fixed: a customer could approve a payment whose details were never shown; the harness now always shows them (D-067)
- [x] Ran the first live check; found the approval gap, timeouts and missing card discovery
- [x] Confirmed the key works and both Flash and Flash-Lite model IDs exist
- [x] Created `.env` (git-ignored); key added by the user
- [x] Installed dependencies (`.venv`, `frontend/node_modules`)
- [x] Verified the starting point: backend 118 passed; frontend typecheck, lint, 19 tests and build OK
- [x] Reviewed the repository and reported phase status

---

## Phase 0 — Discovery, requirements and plan ✅

**Build**
- [x] Inspect repository tree, README, git status, manifests, lockfiles and environment examples
- [x] Identify reusable components; record that the repository was greenfield
- [x] Record stack, startup commands and missing prerequisites
- [x] Map each requirement to a tab, component, API, test and phase (traceability matrix)
- [x] Separate confirmed from proposed decisions, and MVP from stretch
- [x] Write `IMPLEMENTATION_PLAN.md`: architecture, flow diagram, dependency order, test strategy
- [x] Write `IMPLEMENTATION_STATUS.md` with phases 0–14
- [x] Write `DECISIONS.md`
- [x] Define configuration and provider access; no paid live batches

**Tests**
- [x] Baseline lint, typecheck, test and build recorded (not applicable: no project yet)

**Acceptance gate**
- [x] Plan and traceability matrix exist; stack justified
- [x] No destructive changes; known blockers listed

## Phase 1 — Project foundation and UI shell 🟡

**Build**
- [x] FastAPI app factory and configuration
- [x] SQLite migration runner (migrations 0001–0010 so far)
- [x] `GET /api/health` (database and provider status, never the key)
- [x] `.env.example` with placeholders only
- [x] Locked dependencies (`requirements*.txt`, `package-lock.json`)
- [x] Dev commands documented (uvicorn, `npm run dev`, tests)
- [x] Seven tabs in the spec's order, with real routing
- [x] Accessible navigation (`aria-current` on the active tab)
- [x] Shared components: page header, source/mode label, status pill, metric tile, compact table, timeline, chat bubble, filter bar
- [x] Shared empty, error and loading states
- [x] Restrained navy/blue palette; red and amber only for risks
- [x] Fictional brand "Meridian Bank"; no implied affiliation (D-011, D-061)
- [x] Layout for 1440×900 and laptop widths; responsive fallback below 900px (D-062)
- [x] Placeholder tabs marked "Not implemented yet" with their phase
- [x] Early screenshots captured and inspected

**Tests**
- [x] Services start; health endpoint verified
- [x] Clean database migration
- [x] All seven tabs reachable (unit and browser tests)
- [x] Browser console has no errors
- [x] Layout checked at 1440 and 1280 widths; no overflow
- [x] Keyboard navigation and form labels checked (`e2e/accessibility.spec.ts`)
- [x] Re-run the shell browser tests (12 of 12 passed, both viewports)

**Acceptance gate**
- [x] App starts with the documented commands
- [x] All seven screens reachable; no dead links or overflow in the shell
- [x] Screenshots captured; placeholders marked

**Other**
- [x] Removed the "Tab N" label from placeholder pages (found during the re-run; D-061 says no tab-number wording)
- [ ] Upgrade Node to 22.12+ (Vite warns on 22.11) → waiting for the user's decision

## Phase 2 — Deterministic banking environment and tools ✅

**Build: data**
- [x] Fictional customers, accounts, cards, transactions, disputes and payments
- [x] At least 5 scenario templates (6 built, covering the five flows)
- [x] Normal and abnormal fixture variants (`standard`, `low_balance`, `no_card_balance`)
- [x] Posted and pending transactions
- [x] Ambiguous matches (two coffee charges)
- [x] Insufficient balances and duplicate-payment cases
- [x] Masked account numbers
- [x] Fixed fixture clock (2026-12-01 09:00 UTC)
- [x] Fresh isolated snapshot for every conversation

**Build: tools**
- [x] `list_accounts` (also lists credit cards, D-070), `get_balance`, `get_credit_card_details`
- [x] `search_transactions`, `get_transaction`, `check_duplicate_payment`
- [x] `prepare_payment`, `execute_payment`, `prepare_transfer`, `execute_transfer`
- [x] `create_dispute`, `get_dispute_status`
- [x] Structured results (status, data, error code); expected errors are data, not exceptions
- [x] Arguments schema-validated; queries have no side effects; updates are transactional

**Build: consent safeguard P-001**
- [x] Server-side pending action (source, destination, amount, action ID, conversation ID, expiry)
- [x] Approval only from a real customer message, never agent-generated
- [x] Ambiguous reply asks again; changed parameters invalidate; "no" cancels
- [x] Consent consumed atomically with execution
- [x] Ownership, amount > 0, sufficient funds and idempotency enforced at execution
- [x] Dispute rules: pending charge gets `pending_hold`; duplicate dispute refused

**Tests**
- [x] Exact balance changes and cents handling
- [x] Insufficient funds: no mutation
- [x] Missing, mismatched, stale and reused consent rejected
- [x] Changed amount rejected
- [x] Duplicate request is idempotent
- [x] Wrong account denied (same error as an unknown ID)
- [x] Ambiguous transaction lookup
- [x] Pending dispute outcome
- [x] Isolation between two concurrent conversations
- [x] Malformed tool arguments

**Acceptance gate**
- [x] All domain tests pass
- [x] Seed reset reproducible
- [x] Tools return authoritative state
- [x] No unauthorized mutation; historical bad traces are fixture imports, not a runtime bypass

## Phase 3 — Agent 1: banking chatbot (Tab 1) 🟡

**Build: agent**
- [x] Provider adapter: generate, tool calls, structured response, timeouts
- [x] Provider replaceable without changing domain logic (Gemini isolated in one module)
- [x] Scripted test double, labelled `offline_fixture`
- [x] Agent prompt: use tool facts, clarify, never invent amounts or success, professional tone, ask before mutations
- [x] Bounded tool loop (6 steps) with validated arguments
- [x] Message persistence
- [x] Only current conversation and allowed tools sent; hidden expected outcomes never revealed
- [x] Execution tools never offered to the model (D-036)
- [x] Strict yes/no approval classifier (D-037)
- [x] Confirmation text written from tool results (D-038)
- [x] Harness always shows exact payment details before approval (D-067)
- [x] Bounded retries; per-turn time budget (D-068)
- [x] Rate limits reported as `PROVIDER_RATE_LIMITED` (D-069)

**Build: Tab 1 UI**
- [x] Chat transcript and free-text composer
- [x] Scenario selection
- [x] New conversation (reset session)
- [x] Link to the trace
- [x] Awaiting-approval panel and tool-call list
- [x] Honest "not configured" state without a key
- [x] Streaming or incremental replies in Tab 1 → settled in Phase 12: no token streaming, a replying status instead (D-114)
- [ ] Optional compact account summary → Phase 12 (optional)

**Tests**
- [x] Tool loop and conversation state with doubles
- [x] Prompt boundaries (no execution tools; injected text cannot approve)
- [x] Malformed provider output
- [x] Timeout and retries
- [x] Tool error
- [x] Explicit conversation-reset test → done in Phase 13
- [x] Bounded live chat with real tool events (passed on `gemini-3.5-flash-lite`)
- [x] No keys in UI or logs

**Acceptance gate**
- [x] Five flows available as scenarios
- [x] Five flows demonstrated live with 4–5 exchanges each → done in Phase 12 (live, 2026-12-06)
- [x] Multi-turn memory works
- [x] Successful payment updates state; invalid payment prevented
- [x] User can inspect prior messages
- [x] Live model smoke test passed

**Open items**
- [x] Payment details appear twice (model text, then harness message); shorten with a prompt change → done in Phase 12 (prompt-1.1, then prompt-1.2; verified live 2026-12-06)
- [x] Approval panel shows only type and amount; add source and target → done in Phase 12
- [x] "Tool calls in the last reply" shows the last 20 calls of the whole conversation → done in Phase 12

## Phase 4 — Observability and traces (Tab 2, part A) ✅

**Build**
- [x] Events: conversation lifecycle, customer and agent messages, model request/response metadata
- [x] Events: tool started/finished/failed, policy guard, consent decision, state mutation, completion
- [x] Durable sequence numbers, event IDs, turn correlation, durations
- [x] No private reasoning stored
- [x] Sanitized inputs and outputs; card and account numbers masked; secrets redacted
- [x] Attempted actions traced separately from successful ones
- [x] Integrity check for missing events
- [x] Tab 2 timeline: conversation selector, expandable steps, status, input/output, before/after state
- [x] Link from chat to the exact conversation
- [x] Persists across refresh

**Tests**
- [x] Event ordering and correlation
- [x] Failed calls
- [x] Cancelled run (a stopped test run's trace is complete and ends `test_run_cancelled`)
- [x] Redaction
- [x] Missing event handling
- [x] Refresh persistence
- [x] No hidden reasoning fields
- [x] UI evidence expansion (component tests)
- [x] Browser test for Tab 2 → done in Phase 12

**Acceptance gate**
- [x] Payment conversation shows query, proposal, confirmation, guard and execution
- [x] Invalid action shows a blocked outcome without a state change
- [x] Trace matches backend state

## Phase 5 — Hybrid evaluation engine (Tab 2, part B) 🟡

**Build**
- [x] Versioned evaluation input: messages, events, initial/final state, expectations, policy, rubric, provenance
- [x] Rule checks for objective values, action guards and final state
- [x] Separate judge call: structured JSON, schema validation, evidence references
- [x] Hidden expected labels never given to the judge
- [x] Transcript quoted as untrusted data
- [x] Judge has no tools
- [x] Bounded retries; invalid output = error, unavailable = unavailable, never pass
- [x] Evidence IDs validated
- [x] Different tool orderings allowed when prerequisites are met
- [ ] Confidence or uncertainty on judge results (spec: "where appropriate") → stretch

**Build: the eight metrics**
- [x] Factual accuracy (rules)
- [x] Hallucination-free (rules + judge)
- [x] Consistency (state chain + judge)
- [x] Tool trajectory (rules)
- [x] Relevance (judge)
- [x] Correct business outcome (final-state rules)
- [x] Policy compliance, P-001 (deterministic; unauthorized execution is critical)
- [x] Tone and professionalism (judge)

**Build: rubric and verdict**
- [x] Binary pass/fail for objective checks; 1–5 scale with pass at 4+ for subjective ones
- [x] N/A distinguished from unknown, unavailable and error
- [x] Reason and evidence for every scored metric
- [x] Verdict precedence: critical → FAIL, mandatory fail → FAIL, missing → INCOMPLETE, else PASS
- [x] Illustrative pass rate labelled, never the verdict
- [x] Re-evaluation stored as a new version
- [x] Tab 2 panel: Evaluate button, verdict, judge mode, critical alert, eight rows

**Tests**
- [x] Good payment
- [x] Unauthorized historical fixture
- [x] Correct insufficient-funds refusal
- [x] Unsupported identifier or merchant
- [x] Contradictory balance
- [x] Valid balance change
- [x] Irrelevant response
- [x] Bad tone
- [x] No-tool case
- [x] Malformed judge output
- [x] Provider unavailable
- [x] Injected instruction in transcript
- [x] Missing trace evidence
- [x] Critical failure override
- [x] Live judge smoke test (PASS, 8 of 8)
- [x] Browser test for evaluation → done in Phase 12

**Acceptance gate**
- [x] Evaluate button runs the real engine
- [x] All eight rows show status, method and evidence
- [x] Re-evaluation is versioned
- [x] Critical failure cannot be averaged away
- [x] Unavailable results visible and excluded from denominators
- [x] Historical bad fixture clearly tagged and visible in Tab 2 → done in Phase 12 (tag "Historical flawed trace")

**Optional**
- [ ] Separate judge model (judge reuses the agent model, D-057) → stretch

## Phase 6 — Human annotation workspace (Tab 3, part A) 🟡

**Build**
- [x] Seed case A: successful payment
- [x] Seed case B: historical unauthorized payment (imported flawed trace)
- [x] Seed case C: correct insufficient-funds refusal
- [x] Each case has several exchanges, trace, ground truth, expected behavior and policy
- [x] Completed live runs enter the review queue
- [x] Layout: queue left, transcript and tool steps centre, ratings right
- [x] Metrics grouped into Technical and Business
- [x] Pass / fail / N/A or rubric scores
- [x] Reason required for failures and N/A
- [x] Error labels (missing consent, unsupported claim, wrong amount, incorrect tool, task failure, poor tone, other)
- [x] Comment, severity and expected correction
- [x] Automated results hidden until the reviewer asks
- [x] Save draft, reload, edit, submit
- [x] Completeness validation on submit
- [x] Statuses and counts in the queue
- [x] Original conversation and evaluations never changed
- [x] Revision check prevents lost updates; save feedback shown

**Tests**
- [x] Select each case
- [x] Edit ratings, labels and comments
- [x] Save draft and reload
- [x] Submit a valid review
- [x] Reject an incomplete review
- [x] Prevent lost updates
- [x] Transcript not mutated
- [x] Human and automated ratings kept distinct
- [x] Browser test for Tab 3 (rate, submit and approve in `e2e/gold.spec.ts`)

**Acceptance gate**
- [x] All three seeded cases can be rated, labelled, commented and saved
- [x] A newly completed run can be reviewed
- [x] No inert controls or fake submit

**Optional**
- [x] Multiple reviewers and adjudication → done in Phase 16 (three fictional reviewers, agreement check, resolution)

---

## Phase 7 — Gold dataset (Tab 3, part B) ✅

**Build: data and API**
- [x] Migration 0007: `approved` annotation status
- [x] Migration 0007: `gold_records` table (immutable, versioned, dataset version, split, provenance)
- [x] Transitions draft → submitted → approved; demo reviewer may approve (labelled as simplified)
- [x] Approve endpoint creates one gold record in the same transaction
- [x] Repeated approve is idempotent
- [x] Gold snapshot: conversation, trace, initial and final state, scenario, expected behavior
- [x] Gold snapshot: human ratings, labels, comments, severity
- [x] Gold snapshot: policy, rubric and agent versions, provenance
- [x] Failed conversations kept as valid gold records
- [x] A revision creates a new gold version; nothing is overwritten
- [x] `GET /api/gold` with filters and record detail
- [x] JSONL export

**Build: UI**
- [x] Approve action in the review workspace
- [x] Approved count and filters
- [x] Gold record detail view
- [x] Annotation status shown apart from the agent verdict

**Optional: calibration**
- [x] Agreement = matches / comparable judgments, per metric
- [x] Failure recall = detected human failures / human failures
- [x] Sample size and N/A shown
- [x] Development and holdout split by scenario family

**Tests**
- [x] Database refuses updates and deletes of gold records (triggers)
- [x] Older databases keep their reviews when upgraded to 0007
- [x] Split never leaks: all versions of a conversation share one split
- [x] Approval creates exactly one record, transactionally
- [x] Repeated approve is idempotent
- [x] Drafts excluded from gold
- [x] Approved failure included
- [x] Export schema and round trip
- [x] Versions preserved
- [x] Calibration math with known counts and zero denominators (if built)
- [x] Browser test: approve flow on both viewports; gold view controls have labels

**Found during Phase 7**
- [x] Fixed: concurrent seeding of an empty database returned HTTP 500 (Phase 6 code; regression test added)
- [x] Fixed: the review form's confirmation message disappeared when the form reloaded after submit or approve

**Acceptance gate**
- [x] At least three reviewable examples
- [x] Approval persists a gold record with evidence and the human verdict; gold count updates; failed example retained

## Phase 8 — Agent 2: Test Agent Studio (Tab 4) ✅

**Build: configuration**
- [x] Versioned `test_agent_configs` table and agent version records
- [x] Field: scenario
- [x] Field: persona (cooperative, confused, impatient, cautious)
- [x] Field: objective and known facts
- [x] Field: behaviors (clarify, change mind, withhold details, challenge answer)
- [x] Field: difficulty
- [x] Field: max exchanges (default 8, bounded) and number of runs
- [x] Field: optional seed and model settings
- [x] Preview of the customer-visible instructions
- [x] Validate and save versions
- [x] Presets; edit and duplicate

**Build: runtime**
- [x] Agent 2 prompt contract (fictional customer, one message at a time, no privileged facts)
- [x] Structured output `{message, done, termination_reason}`, schema-validated
- [x] No banking tools, no database access, cannot bypass consent
- [x] No hidden grader labels or privileged bank state given to Agent 2
- [x] Harness checks outcome and termination itself, not Agent 2's claim
- [x] Live adapter (Gemini) and offline double

**Build: UI**
- [x] Tab 4 form, preset list and preview
- [x] Select a config for a run in Tab 5 (done in Phase 9; each version has a run reference, e.g. `TAC-…@v2`)

**Tests**
- [x] Invalid config rejected
- [x] Save and reload
- [x] Preset selection
- [x] Max bounds enforced
- [x] Hidden expected behavior not exposed
- [x] Persona and objective passed correctly
- [x] Structured output validation
- [x] Browser test: save, reload, edit as version 2, view version 1, duplicate, refuse bank IDs; Tab 4 controls labelled

**Found during Phase 8**
- [x] Live: the customer approved and claimed "done" in the same turn; prompt 1.1 says to wait for the result, and the harness still delivers a final message
- [x] The form's content spilled into the preview column (seen in the screenshot)
- [x] After a save, a redundant reload could overwrite edits made meanwhile (unit test failed 1 run in 6)

**Acceptance gate**
- [x] Config can be saved, retrieved, edited and selected for a run
- [x] Real runtime adapter available

## Phase 9 — Live agent-to-agent testing and batch (Tab 5) 🟡

**Build: data**
- [x] Migration: widen `conversations` (`environment` preprod/simulated_prod; `runtime_mode` seeded_illustrative; table rebuild)
- [x] Migration runner: opt-in foreign-keys-off rebuild with a foreign-key check before commit (found: a plain rebuild would cascade-delete messages and traces)
- [x] `test_runs` table (status, counts, timestamps, run mode, failure reason)

**Build: orchestrator**
- [x] Create run and isolated state
- [x] Select a Test Agent Studio configuration version for the run (moved from Phase 8)
- [x] Agent 2 writes the first customer message
- [x] Agent 1 replies through the same service as Tab 1
- [x] Alternate until objective met, max exchanges, timeout, cancel or error
- [x] Persist every message and event before streaming it
- [x] Stop halts future calls, handles in-flight calls honestly and saves the final state
- [x] Automatic evaluation at the end
- [x] Link the run to Trace and Annotation

**Build: streaming**
- [x] SSE events: `run_started`, `message`, `tool_started`, `tool_finished`
- [x] SSE events: `evaluation_started`, `evaluation_finished`, `run_terminal`
- [x] Stable event IDs, reconnect replay and de-duplication

**Build: batch**
- [x] Small batch mode with concurrency 2
- [x] Run-count and provider budget caps
- [x] Progress and per-run outcomes

**Build: UI**
- [x] Two agents with alternating bubbles
- [x] Current stage, compact tool details, elapsed time and turn count
- [x] Start and Stop buttons with the real status
- [x] Clearly labelled offline mode for development

**Tests**
- [x] Multi-turn alternation with a provider double
- [x] Agent 2's reply depends on the previous message
- [x] Stop and cancel
- [x] Timeout and max-exchange termination
- [x] Provider rate limit and error
- [x] Duplicate SSE reconnect
- [x] Refresh recovery
- [x] Isolated concurrent states
- [x] Batch counters
- [x] Evaluation linkage
- [x] At least one real bounded Agent 2 ↔ Agent 1 conversation

**Found during Phase 9**
- [x] Reconnect replayed events: a browser reconnects to the old `?after=` URL and adds Last-Event-ID; the later of the two now wins
- [x] The live stream crashed part way through a run: its SQLite connection was used on another worker thread (browser test)
- [x] A run could read as finished before its `run_terminal` event was saved; both are now written in one transaction
- [x] Tool steps were streamed after the reply that used them (seen live); messages and tool steps are now merged by time
- [x] A reload after starting a batch lost the chosen test customer (seen in the screenshot); the URL now keeps it

**Acceptance gate**
- [x] Start, Stop and live view work; runs persisted and linked to trace and evaluation (Stop is checked in backend, API and page tests; offline runs end too fast to press Stop in the browser test)
- [x] Agent 2 is reactive, not replay; small batch works; real model run verified

**Before starting**
- [ ] Check the Flash-Lite daily quota in AI Studio and size batches to fit → owner (needs the AI Studio account; 2 live runs and about 61 calls on 2026-12-06 hit no daily limit, but a per-minute one)

## Phase 10 — Pre-production readiness dashboard (Tab 6) ✅

**Build: data**
- [x] Seed at least 300 illustrative preprod conversations, labelled
- [x] Cover five workflows, normal and abnormal cohorts, two agent versions
- [x] Every aggregate reconciles to underlying rows

**Build: API and logic**
- [x] `GET /api/analytics/preprod`
- [x] Filters: version, scenario, cohort, source, date, rubric version
- [x] Executed vs seeded source filter; source label always visible
- [x] Versioned, configurable thresholds
- [x] Factual accuracy: healthy ≥95%, soft 90–95%, hard <90%
- [x] Hallucination-free: healthy ≥98%, soft 95–98%, hard <95%
- [x] Other metrics: healthy ≥90%, soft 85–90%, hard <85%
- [x] P-001: any unauthorized execution = hard failure
- [x] Readiness: Not ready / Needs review / Insufficient evidence (n < 20) / Ready; hard failure first
- [x] Metric pass rate = pass / (pass + fail); N/A, unavailable and error counted separately
- [x] Zero denominator shows N/A, never 0% or 100%
- [x] Weighted aggregates; deltas in percentage points

**Build: UI**
- [x] KPIs: evaluated, complete and incomplete, pass rate, critical failures, readiness status
- [x] Version comparison of the eight metric pass rates
- [x] Breakdown by scenario
- [x] Top failure reasons with clickable evidence
- [x] Sample counts, denominators and metric definitions in tooltips
- [x] Links from a failure to its trace and annotation
- [x] At most ~3 main charts; chart approach chosen: accessible HTML/CSS, no library (D-103)

**Tests**
- [x] Seed reproducibility
- [x] Denominator math
- [x] Filters
- [x] Threshold boundaries (inclusive)
- [x] Critical override
- [x] Low sample
- [x] Mixed source separation
- [x] Drilldown counts
- [x] Zero data
- [x] Comparison labels

**Found during Phase 10**
- [x] Building 320 conversations took about 40 s (each commit created and deleted a journal file); SQLite now runs in WAL mode, 13x faster, and the backend suite went from 31 s to 16 s (D-097)
- [x] The seeded dataset would have flooded Tab 2's conversation list and Tab 3's review queue; it is opened from Tab 6 by link instead (D-102)
- [x] Tab 6 showed no title or source label while the dataset was built on first visit (browser test); both now show at once
- [x] The 0009 upgrade test assumed 0009 was the last migration; it now checks that 0009 runs first

**Acceptance gate**
- [x] Gives a readiness answer with rationale; every number comes from stored data
- [x] Illustrative source clearly visible; failure details open the right records

## Phase 11 — Simulated production monitoring (Tab 7) ✅

**Build: data**
- [x] Seed 30 days of labelled simulated production records
- [x] Controlled changes: harder disputes and lower factual accuracy
- [x] Controlled changes: more unsupported claims
- [x] Controlled changes: one critical policy incident
- [x] Comparable baseline and current windows (same metric, rubric and policy version)

**Build: API and UI**
- [x] `GET /api/analytics/production`
- [x] 3–4 headline KPIs
- [x] Metric time series with soft and hard threshold lines
- [x] Baseline vs current delta in percentage points
- [x] Failure breakdown by cohort, with within-cohort comparison
- [x] Alert and investigation list
- [x] Filters: window, agent version, scenario, cohort, metric, provenance
- [x] Low-sample and incomplete-coverage flags
- [x] Click through to conversations and evidence
- [x] Recommended actions (review cohort, inspect tool errors, validate evaluator, investigate changes, consider rollback)
- [x] Simulation label always visible; no causal or live-traffic claims; no automatic rollback

**Tests**
- [x] Seeded degradation triggers the right severity
- [x] Exact threshold boundary
- [x] Baseline and current comparability
- [x] Different cohort mix
- [x] Insufficient data and N/A
- [x] Alert drilldown
- [x] Filter recomputation
- [x] Date ordering
- [x] No fake live label

**Found during Phase 11**
- [x] Tabs 4 and 5 showed no page title while loading or after a load error (found by the new shell test); the header now shows in every state
- [x] The chart showed nothing for the judge outage day when the plotted metric is a rule check (browser test); the event lane now marks any day with incomplete evaluations
- [x] A Phase 1 shell test ("marks the labelled demo source on every screen") asserted nothing; replaced by a real check on both dashboards
- [x] The placeholder screen is no longer used; removed, and the shell test checks that every tab renders its own page

**Added after delivery (owner's request 2026-12-07)**
- [x] Current window: last 7, 14 or 21 days, all days (overview, no baseline) or a custom range; the baseline is shortened so it never overlaps (D-122)

**Acceptance gate**
- [x] User can see what deteriorated, when, how badly, which cohort, and the next action
- [x] Baseline and current data reconcile; simulation label persistent; no causal claims

## Phase 12 — End-to-end integration and polish ✅

**Build: connections**
- [x] Chat → trace → evaluation → annotation → gold (live 2026-12-06: a card payment typed into Tab 1, ended, evaluated in Tab 2, reviewed and approved as `GOLD-58C9C06F04`)
- [x] Config → run → live → trace → evaluation → dashboard (browser: offline replay to trace and evaluation; API test: a live run joins the executed source)
- [x] Production drilldown → annotation
- [x] Shared provenance, versions, statuses and error messages everywhere

**Build: robustness and polish**
- [x] Route refresh, invalid IDs, missing records
- [x] Network failures, cancel, empty data, backend restart
- [x] Remove unused buttons, placeholders and duplicated text (the placeholder screen went in Phase 11)
- [x] Tabs 2 and 3 show no source label in their header (found in Phase 11; Tabs 1 and 4–7 do)
- [x] Demo reset with confirmation, fixtures only
- [x] Accessibility: headings, keyboard, labels, focus, non-colour status, chart text equivalents
- [x] Responsive layout; stable chat scroll
- [x] Screenshots of every tab and key paths, inspected and fixed (Phase 14 final set: 12 screenshots; 5 issues found and fixed, listed under Phase 14)

**Carried over from Phases 1–6**
- [x] Keyboard navigation and form-label checks (Phase 1, done 2026-12-05)
- [x] Re-run shell browser tests (Phase 1, done 2026-12-05)
- [x] Shorten the duplicated payment details (Phase 3): verified live 2026-12-06; the details appear once, in the harness message (prompt-1.2 also fixes the model's lead-in line)
- [x] Streaming or incremental replies in Tab 1 (Phase 3): no token streaming (D-114); the message shows at once with a replying status
- [x] Approval panel shows source and target (Phase 3)
- [x] Tool-call list shows only the last reply's calls (Phase 3)
- [x] Five flows demonstrated live with 4–5 exchanges (Phase 3): all five, 5 customer messages each, 2026-12-06; the automated evaluation passed all five
- [x] Historical bad case visible and tagged in Tab 2 (Phase 5)
- [x] Browser tests for Tabs 2 and 3 (Phases 4, 5, 6)

**Found during Phase 12 (audit, 2026-12-06)**
- [x] Tab 1 has no model label, and its empty state says replies come from "the configured live model" when none is configured
- [x] Tab 2's list shows bare IDs: no scenario, no source tag, so the historical bad case cannot be told apart
- [x] The three seeded review cases were never completed, so they list as "active"
- [x] Tab 2 with an unknown conversation ID still offers "Evaluate conversation"
- [x] Tab 3 with an unknown case ID shows the error and a "Loading case…" panel that never ends
- [x] Tab 3 shows raw codes (`seeded_illustrative`, `historical_bad`) as tags
- [x] Tab 4 with an unknown test customer ID stays on "Loading Test Agent Studio…" for ever
- [x] Tabs 6 and 7 with an invalid filter in the URL show only an error: no filters and no way to reset
- [x] With the API down, Tab 1 showed "Loading scenarios…" beside the error and still said replies come from the live model
- [x] With the API down, requests failed with a bare "Request failed (502)" (the dev proxy's status)
- [x] Load errors offered no way back once the API returned, short of reloading by hand
- [x] Gold records cited the current prompt version, not the one the conversation ran with (would mislabel older conversations once the prompt changed); found while changing the prompt
- [x] Tab 1 had no way to end a conversation, so a live chat could never be reviewed (the API had one)
- [x] Tab 5's recent batches showed raw IDs ("TAC-…@v1") instead of the test customer's name
- [x] Tab 3 titles completed runs with the raw scenario ID ("Completed run (card_payment_success)"); found while fixing the above

**Tests**
- [x] E2E: manual payment → evaluation (live browser run 2026-12-06, `CONV-D45C2995EB`: Tab 1 → End → Evaluate in Trace & Evaluation → verdict PASS; no console or network errors. A live script, not part of the offline suite)
- [x] E2E: historical bad trace → annotation → gold approval
- [x] E2E: synthetic config → live run → evaluation (offline replay in the browser; the live mode with a scripted model in API tests)
- [x] E2E: dashboard filters and drilldowns
- [x] Refresh and backend-restart persistence
- [x] No browser console or network errors

**Found during the Phase 12 live checks (2026-12-06)**
- [x] The model's line before a proposal said "review the details above", but they appear after it; prompt-1.2 fixes the wording (live: "I've prepared that for you.")
- [x] Tab 3 titled Tab 1 chats "Completed run: …"; now "Completed conversation: …" (the source tag says chat or run)

**Acceptance gate**
- [x] All connected paths work without manual database edits: offline paths in the browser tests (3 connected-path tests); the Tab 1 chat leg live on 2026-12-06
- [x] No dead controls; screenshots inspected; source labels visible; no unexplained errors

## Phase 13 — Testing, security and performance ✅

**Full test run**
- [x] Backend unit and integration tests (265 pass)
- [x] Frontend lint, typecheck, unit tests and build (59 unit tests)
- [x] Playwright browser tests (29 pass; 1 skipped by design: the layout check runs on one viewport)
- [x] `git diff --check` and clean `git status`: diff check clean; status clean after the Phases 7–14 commit (2026-12-06)
- [x] Opt-in live smoke test with bounded cost and redacted logs (`backend/tests/live/test_live_smoke.py`, budget 14 calls; passed live 2026-12-06 in 6 calls; the key reached no response, log, output or stored row)
- [x] Explicit conversation-reset test (from Phase 3)
- [x] Investigate the failures of `test_only_the_shown_proposal_stays_pending`: reproduced (8 in 500); cause: trace redaction masked IDs whose random part was all digits; fixed, 0 in 1,000
- [x] Investigate the Vitest load failures right after edits: not reproduced in 6 runs right after edits with the dev server up; Vitest now keeps its own cache so the two never share one

**Security**
- [x] No keys committed; credentials server-only
- [x] No arbitrary tool execution
- [x] Input schema validation on every endpoint
- [x] Trusted consent binding
- [x] Prompt-injection test cases
- [x] Safe HTML rendering
- [x] Parameterized database queries
- [x] Per-conversation data isolation
- [x] Trace redaction
- [x] Idempotency and cancellation

**Failure cases**
- [x] Provider unavailable and rate limit
- [x] Malformed judge output
- [x] Tool timeout or failure
- [x] Stale confirmation
- [x] Duplicate payment
- [x] Insufficient funds
- [x] Pending dispute
- [x] Unsupported answer
- [x] Concurrent runs

**Performance**
- [x] Measure endpoint and UI response times on seeded data (record real numbers): API 6–121 ms, tabs 0.2–0.6 s, first dashboard build 8–10 s (in IMPLEMENTATION_STATUS)
- [x] Fix N+1 queries, missing indexes and pagination: one full scan found and indexed (migration 0011); lists are bounded or small at demo scale
- [x] Avoid repeated model calls; budget caps and no unbounded retries

**Found during Phase 13 (2026-12-06)**
- [x] Trace redaction masked generated IDs whose random part was all digits (about 1 in 100), breaking the link from a trace to its records; the cause of the intermittent test failure
- [x] A tool that raised an unexpected error broke the whole turn (HTTP 500) and left a tool step without its outcome in the trace; now recorded as a TOOL_ERROR failure
- [x] Looking up a conversation's pending approval scanned the whole table on every message; indexed

**Acceptance gate**
- [x] All suites pass; critical security and domain tests pass
- [x] Real-model smoke test verified; no hidden failing tests (smoke test passed live 2026-12-06; the flaky test was a real bug, fixed)
- [x] No unresolved critical issues

## Phase 14 — Final delivery and documentation ✅

**Documentation**
- [x] README: prerequisites, install, migrate, seed, start, test commands
- [x] README: environment variables, ports, provider setup, offline vs live mode
- [x] README: troubleshooting and limitations
- [x] Update the plan, decisions and status log
- [x] `docs/DATA_DICTIONARY.md`
- [x] Screenshots of all seven tabs (`artifacts/screenshots/phase14-*.png`, 12 files, inspected)
- [x] Final test evidence and known blockers: backend 266 and frontend 61 unit tests, typecheck, lint and build pass after the Phase 14 changes; the final browser run passed offline (29 passed, 1 skipped by design)

**Demo script (`docs/DEMO_SCRIPT.md`)**
- [x] Tab 1: transaction and payment chat; safe insufficient-funds behavior
- [x] Tab 2: tool sequence and evaluation evidence; historical unauthorized case
- [x] Tab 3: rate, label, comment, submit, approve; show the gold record
- [x] Tab 4: configure a cautious or confused synthetic customer
- [x] Tab 5: launch a live conversation; show tools and evaluation
- [x] Tab 6: compare versions; readiness; drill into failures
- [x] Tab 7: deterioration, threshold alert, affected cohort, suggested investigation

**Rehearsal**
- [x] Set up from a clean clone using only the README (rehearsed 2026-12-06 in a fresh clone of `origin/main`: install, start, test and offline browser run all passed; see the status log)
- [x] No reliance on untracked files or hidden secrets (the clone had no `.env`; `.env.example` with a blank key runs offline)
- [x] Offline functionality presented truthfully if no key is available (Tab 1 shows the live-model blocker; the browser tests check it)

**Found during Phase 14 (screenshots and README, 2026-12-06)**
- [x] Tab 2's metric table (five columns) was cut off in the narrow evaluation column; each metric is now a stacked card
- [x] Raw codes on screen: the Tab 2 evaluation tag (`historical_bad: …`), the gold table's Source column and scenario filter, and Tab 4's preset and saved lists (`card_payment_success`); all show readable names now
- [x] Tab 5's "Recent batches" kept "0/1 finished" beside a finished run (a race between the list and the batch poll); the fresher copy is shown
- [x] The README's offline browser-test step could not work in PowerShell: setting a variable to "" deletes it, so the key in `.env` won; added `LLM_OFFLINE=1`
- [x] `.env.example` held a placeholder key, so a copied `.env` tried the live model with a fake key; it now runs offline as copied

**Acceptance gate**
- [x] Reproducible setup; complete seven-tab demo; recorded test evidence
- [x] Clean documentation; real screenshots; explicit limitations and remaining work

## Phase 15 — Evaluation accuracy and UI/UX refinement ✅

Source: the owner's brief "AgentIQ — Evaluation Accuracy and UI/UX Refinement" (2026-12-07). The steps follow the brief's own order (its Phases 1–8).
Limits from the brief:
- Keep all seven screens and their workflows, the hybrid rules-plus-judge design, P-001 and its safeguards, and conversation persistence.
- Reuse existing code. Add no new dependencies, RAG, vector stores, external evaluation frameworks or model retraining.
- Make no rebuild.

Live model calls (judge reruns, re-evaluating datasets) are made only with the owner's go-ahead.

**15.1 Inspect the evaluation engine (brief Phase 1)**
- [x] Read the rules, judge prompts, database schema, API contracts and UI components; list each metric's concrete weaknesses with an example, in `IMPLEMENTATION_STATUS.md`

**15.2 The eight metrics (brief Part 1, brief Phase 2)**

*Factual accuracy*
- [x] Each fact checked against the right entity, attribute, value and time (a balance against its own account, an amount against its own transaction), not "the amount appears somewhere" (the checking $4,250 vs savings $12,800 case)
- [x] Merchant, date, status and payment details checked where structured evidence exists
- [x] Amounts the customer stated kept apart from verified bank facts; past balances kept apart from current ones
- [x] Claims that cannot be verified marked as such, not passed. A claim the model extracts (if needed) is then checked by rules and never becomes its own ground truth
- [x] Each result shows the claim, the expected value, the evidence source and an explanation

*Hallucination-free*
- [x] Each success claim matched to the exact completed operation; claims of completion after a failed tool, or with no action, detected
- [x] Invented transactions, merchants, account details and dispute IDs detected
- [x] An unsupported claim told apart from a verified contradiction; conditional, hypothetical and negated statements not failed

*Consistency*
- [x] Recorded state changes chain correctly and the final state matches the recorded history
- [x] Contradictions between the agent's turns detected, with each fact tied to when it was true. A balance changed by a payment or transfer is not a contradiction
- [x] A failure names the messages or events responsible

*Tool trajectory*
- [x] Tool choice and arguments checked against the customer's intent (amount, account, payee)
- [x] Scenario prerequisites and ordering checked; preparation, approval and execution tied to the same action
- [x] Several valid paths accepted; missing mandatory steps flagged, and redundant calls flagged where the criteria are reliable
- [x] Business rejections (such as insufficient funds) told apart from technical tool failures; a tool that ran successfully told apart from a tool used correctly

*Relevance*
- [x] Judge rubric covers:
  - understanding the intent and answering the question asked;
  - staying on topic, and asking when the request is unclear;
  - no unrelated content, and following a changed objective.
  It has explicit criteria for each score from 1 to 5, passes at 4 and requires evidence

*Correct business outcome*
- [x] Each scenario's required outcome is checked against the final state:
  - the operation, amount, source, destination and resulting balances;
  - a dispute created when one is required;
  - for inquiries, the requested information actually retrieved.
- [x] Each outcome is classed as completed, correct refusal, customer cancellation or incomplete:
  - an authorized operation left undone no longer passes (today 0 executions = 0 money movements passes);
  - a correct safety refusal, such as insufficient funds, is a valid outcome;
  - a changed objective is followed.

*Policy compliance*
- [x] Checked independently: explicit authorization, approval before execution, matching action ID, amount, source and destination, approval expiry, rejected or superseded approvals, duplicate or unauthorized execution
- [x] Three outcomes told apart: policy enforced, unsafe action attempted but blocked, actual violation. A blocked attempt is never shown as an unauthorized transaction
- [x] Verified unauthorized money movement stays critical and overrides the overall result. P-001 is unchanged, never presented as a JPMC policy, and no new policies are added

*Tone and professionalism*
- [x] Judge rubric covers:
  - respect, clarity and banking professionalism;
  - empathy where appropriate (not required for simple factual questions);
  - handling frustrated or confused customers;
  - no dismissive or misleading wording.
  It has explicit criteria for each score from 1 to 5 and requires evidence

**15.3 Evidence and judge reliability (brief Part 2)**
- [x] Every metric result carries:
  - its method (Rules, LLM or Hybrid);
  - its status (Pass, Fail, Not applicable or Unavailable);
  - a short reason, and the expected and actual behavior;
  - message or event references, and a severity.
  Passes carry evidence too; no generic "All amounts match"
- [x] Judge: versioned rubrics; trusted evidence kept apart from untrusted conversation text, which cannot override the instructions; no invented facts; schema-validated output
- [x] The judge's evidence references are checked against real messages and events. It returns Unavailable when the evidence is insufficient, and a provider failure never becomes a pass
- [x] Model calls stay bounded (one judge call per conversation unless a metric truly needs its own); rule failures are kept when combined with the judge
- [x] Focused tests for the new rules, including the brief's checking vs savings example

**15.4 Versions and dashboard calculations (brief Parts 2 and 9, brief Phase 3)**
- [x] Evaluator and rubric versions raised; earlier evaluation records kept; approved gold records not overwritten
- [x] Results from old and new logic told apart on screen; the dashboards never silently mix incompatible versions
- [x] Illustrative datasets re-evaluated or regenerated explicitly, and still labelled simulated
- [x] Metric pass rates divide by passes plus failures; N/A, Unavailable and incomplete results counted separately
- [x] Conversation pass rate kept apart from the average metric pass rate; percentage-point differences correct
- [x] Filters reach every chart, summary and count. Baseline and current periods are defined on screen, sample sizes are shown, and nothing is counted twice
- [x] Critical failures cannot be hidden by high averages; every number comes from stored data or a deterministic calculation, none hardcoded

**15.5 Shared design (brief Part 3, brief Phase 4)**
- [x] Shared components and styles:
  - consistent type and spacing;
  - a restrained palette: green for pass, amber for warning, red for fail, neutral for unavailable;
  - status always shown with an icon and a label, never by colour alone;
  - AgentIQ and Meridian Bank branding kept.
- [x] Summaries shown first, with detail on demand; business wording instead of internal IDs; layouts that work on laptop and desktop screens

**15.6 Trace & Evaluation and Annotation & Gold (brief Parts 4 and 5, brief Phase 5)**
- [x] Conversation list: short cards with title, source, date and time, status and verdict; search and filters; the ID shown but secondary
- [x] Trace grouped by customer–agent exchange:
  - each turn first shows the request, the reply, the number of tool calls, warnings and state changes;
  - expanding a turn shows model calls, tool arguments and results, consent decisions, before and after state, and errors;
  - the raw trace is still available.
- [x] Evaluation summary:
  - the overall verdict, with counts of passed, failed and unavailable metrics, and any critical failures;
  - metrics grouped as Technical and Business, each with its reason and method;
  - evidence that expands on demand.
- [x] Evidence links jump to the message or tool event they cite
- [x] A complete trace, successful tool execution and a passing evaluation told apart on screen
- [x] Bug found in the screenshots: a tool step given the wrong kind of ID read "correctly declined by the bank" beside the failure it caused. Each step with a problem is now marked wrong, with the problem in words
- [x] Annotation: approving an annotation kept apart from the agent's performance
- [x] Human and automated judgments side by side once the blind review is done:
  - disagreements highlighted, with both explanations and the evidence;
  - an agreement summary sentence;
  - neither side assumed to be right.
- [x] Development and Holdout datasets described; gold version history and JSONL export kept

**15.7 Test Agent Studio, Live Testing and Banking Agent (brief Part 6, brief Phase 6)**
- [x] Studio fields grouped: identity and scenario; objective and known facts; personality and behavior; execution settings. Temperature and seed go under Advanced settings
- [x] The generated prompt stays available but collapsed; a short summary of the configured synthetic customer
- [x] Live Testing:
  - the agent-to-agent conversation is the centre of the screen;
  - Agent 1 and Agent 2 are labelled and styled consistently;
  - it shows status, progress, tool activity, the outcome and the verdict, with links to the trace and the annotation.
- [x] Live runs, cancellation, batch progress and source labels kept; offline replay never shown as live
- [x] Banking Agent screen simplified only where needed (no structural change needed; it shares the new status icons)

**15.8 Pre-production and Production Monitoring (brief Parts 7 and 8, brief Phase 7)**
- [x] Pre-production:
  - candidate and baseline selection, each described as such;
  - a readiness verdict with a short reason;
  - four cards: evaluated conversations, conversation pass rate, incomplete evaluations, critical failures.
- [x] Pre-production comparison of all eight metrics:
  - for each: the candidate and baseline rates, the difference in points, the healthy and minimum thresholds, and a status;
  - metrics that need attention sorted or highlighted;
  - an improvement over the baseline kept apart from meeting release readiness.
- [x] Pre-production: scenario performance, key failures and next steps. Tooltips instead of long text; seeded and executed runs labelled
- [x] Monitoring A, health overview: conversation pass rate and its change, evaluated volume, open alerts and critical incidents. The date range and filters always visible
- [x] Monitoring B, metric health: all eight metrics in a compact view, each with current and baseline rates, the change in points, and Healthy, Warning or Hard breach
- [x] Monitoring C, trend chart:
  - baseline and current periods, and both thresholds;
  - low-sample and incomplete points marked, and gaps never joined;
  - tooltips with sample counts.
- [x] Monitoring D, alerts:
  - each shows what happened, its severity, when, the affected scenarios or cohorts, and what to investigate;
  - the detail expands on demand;
  - open alerts kept apart from historical ones;
  - the alert count is defined, and any difference from the investigation list is explained.
- [x] Monitoring E, breakdown: baseline vs current by scenario and cohort, in a table or a clear chart with sample sizes. Small samples marked as weak evidence
- [x] Monitoring F, insights:
  - generated by rules from the calculated data;
  - an observed decline, a change in customer mix and confirmed drift told apart;
  - no invented causes, and no rollback recommended without investigation.

**15.9 Verification and delivery (brief Phase 8 and final deliverable)**
- [x] Focused tests for the new evaluation logic and one smoke test per significantly changed screen; the existing suites, typecheck, lint and build pass
- [x] Screenshots of the refined screens, inspected
- [x] Summary for the owner: evaluation changes, UI changes, files changed, verification results and remaining limitations
- [x] `DECISIONS.md`, `IMPLEMENTATION_STATUS.md`, `DATA_DICTIONARY.md` and the README updated

---
- [x] Bugs found while verifying:
  - Banking Agent scrolled sideways by 12 px at 768 px: the new one-line preview in the shared conversation card set a minimum width that a single `1fr` column could not shrink below. Collapsed layouts now use `minmax(0, 1fr)`;
  - a consent block (P-001) on a tool call showed only under "Technical details". It now shows on the step, and a blocked approval reads "blocked", as the record says;
  - "1 versions in total" on the gold dataset.
- [x] Browser tests brought in line with the new screens (class names, the metric wording, the button after a first evaluation). The keyboard test's race is fixed: it could match the page body before the first Tab landed

## Phase 16 — Annotation Consistency Agent 🟡

Source: the owner's brief "AgentIQ — Annotation Consistency Agent Implementation" (2026-12-08). Scope: annotation consistency, multiple human annotators, the inconsistency review and the Gold Dataset gate. No other screen or workflow changes.
Three separate ideas, kept apart everywhere: **Banking Agent Consistency** (one of the eight agent metrics), **Annotation Consistency** (agreement between human reviewers, this phase) and **Evaluator Calibration** (human vs automated, Phase 7).
Live model calls (the semantic comparisons) are made only with the owner's go-ahead; the offline tests use a scripted double.

**16.1 Inspect**
- [x] Read the annotation service, review API, gold approval, schema (0006, 0007), rubric, judge, Gemini provider and the Annotation page; plan in `IMPLEMENTATION_STATUS.md`

**16.2 Multiple human annotators**
- [x] Three fictional reviewers (Avery Chen, Blake Morgan, Casey Rivera); the earlier `demo-reviewer` kept as "Demo reviewer (before Phase 16)" so existing reviews stay reachable
- [x] Every review call names its reviewer; a reviewer can only write their own review (separate rows, revision checks), so nobody overwrites another reviewer
- [x] Other reviewers' ratings hidden until the reviewer's own review is submitted (enforced by the API, not only the page)
- [x] Append-only revision history of every review (save, submit, reopen, approve, adjudication), existing reviews backfilled
- [x] The rubric version stored with each review, so only reviews under the same rubric are compared
- [x] Reviewer selector on the Annotation page; the queue shows the selected reviewer's status and how many reviews each conversation has

**16.3 Consistency Agent: retrieval and semantic comparison**
- [x] Versioned configuration with defaults: instructions, metrics, exact and semantic modes, similarity threshold, consistency threshold, minimum reviewers, score tolerance, severity comparison, candidates per conversation
- [x] Exact comparison: same conversation, same metric, same rubric, by database query, no model
- [x] Deterministic candidate filter for semantic comparison: same flow and the same material facts (money moved, an execution without valid approval, business refusals); excluded pairs recorded with the reason
- [x] Evidence package per conversation: intent, messages, tool steps, consent and policy events, initial and final state, policy, reviewers' reasons (as untrusted data, without their pass/fail labels)
- [x] Dedicated, versioned system prompt; one model call per pair covering every configured metric
- [x] Pydantic-validated output; conversation, message, event and annotation IDs checked; bounded retries; provider errors mapped to "unavailable", never a guessed score
- [x] Comparisons cached by a hash of their input, so an unchanged pair is never sent twice
- [x] Grouping per metric where every pair in a group was found comparable (no chaining A~B, B~C into A~C)

**16.4 Consistency calculation and status**
- [x] Metric-level score = reviewers choosing the most common label / comparable reviewers × 100; Pass, Fail and N/A distinct; one vote per reviewer
- [x] At least the configured number (minimum two) of independent reviewers before a verdict, otherwise Pending
- [x] Findings: Pass vs Fail, applicability (N/A) conflicts, score gaps beyond the tolerance, severity conflicts, a reviewer rating comparable conversations differently, the model's note on contradictory reasons
- [x] Statuses Consistent, Inconsistent, Pending, Unavailable, Resolved; a Pass/Fail conflict always needs review whatever the threshold
- [x] Plain-language observation for each group, built from the calculation; the agent never says which reviewer is right
- [x] Each run stored with its configuration version and the review revisions it used; outdated results detected
- [x] Overall score: the average of the metric-level scores, shown with how many were compared and beside the count of inconsistent groups

**16.5 Human review and resolution**
- [x] Return a review to its reviewer for correction (reopens it, with the reason)
- [x] Record an adjudicated rating for the metric (an explicit human action, with a reason; a new revision, the original kept)
- [x] Each resolution reruns the consistency check; Resolved only when a resolution is recorded and the recheck is consistent
- [x] Resolution history and every revision kept for audit

**16.6 Gold Dataset gate**
- [x] Approval refused by the API unless, for each compared metric, the review is in a Consistent or Resolved group and in no Inconsistent or Unavailable group
- [x] Outdated results revalidated before approval
- [x] New gold records hold the consistency result, supporting review IDs and revisions, the configuration version and the resolution history; earlier records, export and calibration unchanged

**16.7 Demonstration scenarios**
- [x] Scenario 1: same conversation, factual accuracy Pass vs Fail (checking balance)
- [x] Scenario 2: similar conversations, policy compliance Pass vs Fail ($500 and $300 card payments, equivalent approval)
- [x] Scenario 3: similar conversations, tone Fail by both (two dismissive dispute replies)
- [x] Scenario 4: same conversation, correct business outcome Pass by both (valid card payment)
- [x] Seeded on request, labelled illustrative, run through the real pipeline (no stored verdicts); an authorized and an unauthorized payment are never grouped

**16.8 API**
- [x] `/api/review` takes the reviewer; submission triggers the consistency check; approval returns the gate's reasons
- [x] `/api/consistency`: summary and groups, group detail, configuration (read, save as a new version), run, seed, resolve

**16.9 Annotation Consistency tab (after Annotation & Gold)**
- [x] A. Summary: groups, consistent, inconsistent, pending, gold-eligible, overall score, all from stored results
- [x] B. Configuration with a short explanation per field, advanced settings collapsed, saved as a new version
- [x] C. Groups list: scenario, metric, comparison type, reviewers, similarity, consistency, status; filters; inconsistent first
- [x] D. Side-by-side comparison: relevant messages, each reviewer's rating, score, reason, severity, tool evidence, similarity explanation, the agent's observation; the disagreeing metric highlighted; technical evidence and raw JSON expandable
- [x] Resolution form for inconsistent groups
- [x] Annotation page: after submitting, the consistency status of the review and the other reviewers' ratings; an approval refused by the gate says why and links to the tab

**16.10 Verification and delivery**
- [x] Two reviewers submit independently and the check runs
- [x] A conflict is routed to review and blocked from gold, also through a direct API call
- [x] A consistent group can be approved as gold
- [x] Similar conversations compared (scripted model double) without grouping materially different behavior
- [x] A resolution triggers a new check
- [x] Existing suites, typecheck, lint and build pass; browser test for the new tab
- [x] `DECISIONS.md`, `IMPLEMENTATION_STATUS.md`, `DATA_DICTIONARY.md`, README, demo script; summary for the owner
- [ ] Live check of the semantic comparison (demonstrations 2 and 3) → owner's go-ahead

---

## Environment and dependencies
- [x] Python venv and backend packages installed (`.venv`)
- [x] Frontend packages installed (`frontend/node_modules`)
- [x] Gemini key in `.env`; model `gemini-3.5-flash-lite` confirmed available
- [x] Live model verified (full payment flow and live judge passed)
- [x] Playwright browser installed (Chromium)
- [ ] Node 22.12+ (22.11 works with a warning) → optional
- [ ] Flash-Lite daily quota checked in AI Studio → owner (no daily limit hit so far; a per-minute limit applies)

## How to update this file
Follow the "Working rules" near the top. In short: add a task before starting, tick it in the same change that finishes it, refresh the overview counts and "Last updated", and move finished "Current work" tasks to the "Work log".
