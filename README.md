# AgentIQ — Agent Evaluation & Data Annotation Platform

AgentIQ is a locally runnable platform for testing, evaluating and reviewing AI agents. The worked example is a consumer-banking assistant that uses deterministic bank tools, requires explicit customer approval before any money moves, and records every step for audit.

**Status:** all 15 phases (0–14) are built and verified. Phase 15, the owner's evaluation-accuracy and UI refinement (evaluation logic `eval-2.0` with rubric `rubric-2.0`), is built and verified offline; see the tracker. Phase 16, the Annotation Consistency Agent (several reviewers, agreement checked before gold, a new Annotation Consistency tab), is built and verified offline; its live semantic comparison waits for the owner's go-ahead. All eight screens work offline, the offline browser and backend tests pass, and the live checks passed on 2026-12-06: the opt-in smoke test, the five Tab 1 flows and a live chat through evaluation and review to the gold dataset. Known agent weaknesses found live are listed under [Known limitations](#known-limitations). The [Phase tracker](docs/PHASE_TRACKER.md) has the task-by-task state, [Implementation status](docs/IMPLEMENTATION_STATUS.md) the evidence and [Decisions](docs/DECISIONS.md) the design choices.

## Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the application](#running-the-application)
- [Offline and live mode](#offline-and-live-mode)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)
- [License](#license)

## Features

| Screen | Description |
|---|---|
| 1 Banking Agent | Chat with the banking assistant. It answers from deterministic bank tools; a payment or transfer is shown in an approval panel (amount, from, to, expiry) and runs only after the customer says yes. "End conversation" closes it for review. The open conversation survives tab changes and page reloads, and a conversation history reopens earlier chats: active ones continue, ended ones are read-only. |
| 2 Trace & Evaluation | A searchable list of conversations with their latest verdict, and each conversation turn by turn: the customer's message, the replies, each tool call with its outcome in words, consent decisions and state changes, with every recorded event a click away. Runs an eight-metric evaluation (rules plus a model judge); each metric says how it was decided (method, expected, found and the checks it made), and evidence links jump to the turn they cite. Results from older evaluation logic are marked. |
| 3 Annotation & Gold | Human review of completed conversations: ratings, error labels, comments, saved drafts with revisions, submission and approval. After submitting, the reviewer can compare their review with the automated result metric by metric (agree, disagree or cannot compare). Approved reviews become append-only, versioned gold records with filters, JSONL export and a calibration view. Since Phase 16 several (fictional) reviewers review independently, other reviewers' ratings stay hidden until you submit, and approval needs agreement (Tab 4). |
| 4 Annotation Consistency | Do human reviewers apply the rubric the same way? Reviews of the same conversation are compared directly; conversations with a single reviewer are compared with similar ones, where the AI model only judges whether the behavior is comparable. Agreement is calculated (reviewers choosing the most common rating ÷ reviewers × 100) per metric. Conflicts are listed side by side with the evidence and go to a person, who reconciles them or returns the reviews, with a reason; the check then runs again. A review becomes gold only when its agreement is Consistent or Resolved. Settings are versioned. |
| 5 Test Agent Studio | Configurable test customers (persona, objective, known facts, behaviours, difficulty, limits). Saves are versioned; presets, duplicate, a preview of the exact instructions and a live sample first message. |
| 6 Live Testing | A test customer and the banking assistant talk to each other: watch each turn and tool step, stop a run, run a small batch (up to 5, 2 at a time) within a daily budget. Each run is saved, traced, evaluated and linked to review. An offline replay mode, clearly labelled, works without a key. |
| 7 Pre-production | Is an assistant version ready to release? A readiness verdict (Ready, Needs review, Insufficient evidence or Not ready) with its reasons, a version comparison on the eight metrics with the ones needing attention highlighted, results by scenario, failures that open their trace and review, and rule-based next steps. Uses an illustrative dataset of 320 scripted conversations, labelled everywhere; live test runs appear as a separate source. |
| 8 Production Monitoring | Does quality hold up after release? The last 7, 14 or 21 days, or any range you pick, against the first two weeks (or all days as an overview): a trend line with healthy and hard limits, the change in each customer cohort and scenario, a metric health table for all eight metrics, rule-based insights that tell a change in customer mix from a change within a cohort, and alerts that say what dropped, since when, where and what to check next. Uses 30 days of simulated production (385 scripted conversations with planned changes), labelled everywhere. |

Every sidebar link brings you back to where you left that tab (the selected run, conversation or review case), so a test run keeps going while you look at other tabs. The sidebar's **Reset demo data…** button deletes all stored data, after a confirmation, and starts the demo again from the fixtures.

## Prerequisites

- **Python 3.11 or later** (developed on 3.12)
- **Node.js 22.12 or later** (developed on 22.11; Vite prints a warning below 22.12, but everything builds and the tests pass)
- **Git**
- About 1 GB of disk for packages and the Playwright browser
- Optional: a Google AI Studio API key for the live model ([Configuration](#configuration))

Commands below are for Windows PowerShell, run from the repository root. On macOS or Linux, use `source .venv/bin/activate` instead of `.\.venv\Scripts\Activate.ps1`, forward slashes in paths, and `export NAME=value` instead of `$env:NAME = "value"`.

## Installation

```powershell
# Backend: virtual environment and packages
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt

# Frontend: packages and the browser used by the end-to-end tests
cd frontend
npm ci
npx playwright install chromium
cd ..

# Settings (as copied, the app runs offline)
Copy-Item .env.example .env
```

There is no separate migrate or seed step:

- **Migrations** (`backend/app/storage/migrations/0001`–`0011`) run every time the backend starts. They only move forward and are recorded in the `schema_migrations` table. The database file is created on first start.
- **Seed data** is created on first use: the three review cases when Tab 3 first opens, the pre-production dataset when Tab 7 first opens, and the simulated production dataset when Tab 8 first opens (each takes a few seconds once). The bank fixtures are copied fresh for every conversation. To seed in advance, with the backend running: `Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/review/seed`, then the same for `/api/analytics/preprod/seed` and `/api/analytics/production/seed`.

## Configuration

Settings are read from environment variables, then from `.env` in the repository root (a real environment variable wins). `.env` is git-ignored; never commit it.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_PATH` | `data/agentiq.db` | SQLite file. A relative path is resolved from the repository root. |
| `LLM_PROVIDER` | (none) | `gemini` is the only provider implemented. |
| `LLM_MODEL` | (none) | Model ID; the project uses `gemini-3.5-flash-lite`. |
| `LLM_API_KEY` | (none) | API key. Blank means offline. The key stays on the server: no endpoint returns it and traces redact it. |
| `LLM_OFFLINE` | (off) | `1` runs offline even when `.env` holds a key. Use it for the browser tests. |
| `AGENTIQ_API_URL` | `http://127.0.0.1:8000` | Frontend only: where the development server sends `/api` requests. |

To turn on the live model, put a key from Google AI Studio in `.env`:

```text
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=your-key-here
```

Restart the backend after editing `.env`; it reads the file at startup. The header then shows the model on Tabs 1, 5 and 6.

### Ports

| Service | Address |
|---|---|
| Backend API (FastAPI) | <http://127.0.0.1:8000> (health check: `/api/health`) |
| Frontend (Vite development server) | <http://localhost:5173>; it forwards `/api` to the backend |

## Running the application

Run these in two terminals from the repository root:

```powershell
# Terminal 1: backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: frontend
cd frontend
npm run dev
```

Open <http://localhost:5173>. The header shows `API: ok` when the backend is reachable. For a guided tour of all eight tabs, follow the [demo script](docs/DEMO_SCRIPT.md).

## Offline and live mode

| | Offline (no key) | Live (key configured) |
|---|---|---|
| Tab 1 chat | Start is disabled; the page says a live model is needed | The assistant answers with the live model |
| Tab 2 trace and evaluation | Works on every stored conversation. Rule metrics are scored; the four judged metrics are "unavailable", so verdicts are FAIL or INCOMPLETE, never PASS | The judge scores the semantic metrics |
| Tab 3 review and gold | Works fully | Works fully |
| Tab 4 annotation consistency | Reviews of the same conversation are compared, resolved and gated; similar-conversation groups show Unavailable, with no score | Similar conversations are compared by the model: one call per new pair, at most 20 per check, unchanged pairs reused |
| Tab 5 test customers | Works; the sample first message needs the live model | Works fully |
| Tab 6 runs | Offline replay of a fixed script for the two card-payment scenarios, labelled as such | Live agent-to-agent runs within the daily budget |
| Tabs 7 and 8 dashboards | Work fully on the illustrative datasets | Live test runs also appear as their own source in Tab 7 |

Every screen labels where its data comes from: live chat, live test run, offline replay, illustrative seeded or historical flawed trace. Nothing offline is presented as a live result.

## Testing

```powershell
# Backend unit and integration tests (repository root, virtual environment active).
# They use scripted model doubles: no key and no model calls.
python -m pytest

# Frontend checks (from frontend/)
npm run typecheck
npm run lint
npx vitest run
npm run build
```

End-to-end browser tests run against a real backend in offline mode, on a scratch database so your demo data is untouched:

```powershell
# Terminal 1 (repository root): offline backend on a scratch database
.\.venv\Scripts\Activate.ps1
$env:LLM_OFFLINE = "1"
$env:DATABASE_PATH = "data/e2e.db"
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2 (frontend/): starts the development server itself if it is not running
npx playwright test
```

The browser tests run on two viewports (1440 and 1280 px wide). Delete `data/e2e.db` to start them from an empty database again. Live checks (a real chat, a payment approval, the live judge, live agent-to-agent runs) are not part of these commands: they need a key and spend model quota. Their results are recorded in the status log.

The opt-in live smoke test makes one balance question, one payment with approval and one judge call against the real model, at most 14 model calls, on a temporary database. It also checks that the key never appears in responses, logs or storage. It is skipped unless you switch it on:

```powershell
$env:AGENTIQ_LIVE_SMOKE = "1"
python -m pytest backend/tests/live -v -s
Remove-Item Env:AGENTIQ_LIVE_SMOKE
```

## Troubleshooting

| Problem | What to do |
|---|---|
| The header shows the API as unreachable, or a page says "Could not reach the API" | Start the backend (Terminal 1) and check <http://127.0.0.1:8000/api/health>. Then use the page's **Try again** button. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, or call `.\.venv\Scripts\python.exe` directly instead of activating. |
| `Port 5173 is in use` or the backend cannot bind port 8000 | Another copy is running. Stop it, or find it with `Get-NetTCPConnection -LocalPort 8000 -State Listen` and stop that process. |
| Every page at port 5173 is `404` or "This localhost page can't be found" | Vite was given an extra argument it read as the folder to serve: in PowerShell, `npm run dev -- --host 127.0.0.1` loses the `--`. Stop it and run plain `npm run dev`. |
| Vite warns about the Node.js version | Node 22.12 or later removes the warning; 22.11 works. |
| Tab 1 says no live model is configured although `.env` has a key | Restart the backend; check that provider, model and key are all set and that `LLM_OFFLINE` is not set in that terminal. |
| A reply fails with `PROVIDER_RATE_LIMITED` | The model's daily free quota or per-minute limit is used up. Wait a minute (or for the daily reset), or use offline mode. |
| A reply says "I ran into a technical problem" | The model call failed; the failed step in Tab 2 shows the code. `PROVIDER_UNAVAILABLE` or `PROVIDER_TIMEOUT`: network or Google's side, try again. `PROVIDER_AUTH_FAILED`: wrong key in `.env`. `PROVIDER_INVALID_REQUEST`: Google rejected the request itself; the backend terminal logs the reason (key masked). |
| Tabs 7 or 8 take several seconds the first time | They build their illustrative dataset once (about 8–10 seconds). Later visits are fast. |
| Browser tests call the live model or fail on Tab 1 | The backend was started with a key. Restart it with `$env:LLM_OFFLINE = "1"`. |
| `Executable doesn't exist` from Playwright | Run `npx playwright install chromium` in `frontend/`. |
| **Reset demo data** says runs are still active | Wait for the test runs to finish, or stop them in Tab 6, then reset. |
| You want a completely fresh database | Stop the backend and delete `data/agentiq.db` (and its `-wal` and `-shm` files), or use **Reset demo data…** in the sidebar. |

## Repository layout

```text
backend/app/agents/         Agent loop, provider interface, Gemini adapter, prompt, tool declarations
backend/app/domain/         Deterministic bank fixtures and tools, money handling, consent (policy P-001)
backend/app/observability/  Trace recording, redaction, state diffs
backend/app/evaluation/     Eight-metric evaluation: rules, judge, verdict
backend/app/annotation/     Human review: seeded cases, queue, revisions, gold records and calibration
backend/app/test_agent/     Test customer configurations, versions, presets and runtime
backend/app/test_runs/      Agent-to-agent runs: orchestrator, budgets, stop, stored live events
backend/app/analytics/      Illustrative datasets, readiness and monitoring
backend/app/api/            HTTP routes
backend/app/storage/        SQLite connection (WAL mode), migrations 0001–0011, demo reset
backend/tests/              pytest unit and integration tests
frontend/src/               React and TypeScript application
frontend/e2e/               Playwright browser tests
docs/                       Plan, tracker, status, decisions, data dictionary, demo script
artifacts/screenshots/      Screenshots cited as evidence in the status log
```

## Documentation

- [Demo script](docs/DEMO_SCRIPT.md): a guided tour of the eight tabs
- [Data dictionary](docs/DATA_DICTIONARY.md): every table, field and code
- [Phase tracker](docs/PHASE_TRACKER.md): one-page status of every phase
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md): evidence, test counts and measurements
- [Decisions and assumptions](docs/DECISIONS.md)

## Known limitations

- **Live model:** the project uses `gemini-3.5-flash-lite`, on which a full live payment with approval, the live judge and live agent-to-agent runs passed (2026-12-05 and 2026-12-06). Free-tier daily quotas are small; when one runs out, replies fail and the trace shows `PROVIDER_RATE_LIMITED`. No token streaming: a reply appears whole, with a "replying" status meanwhile.
- **Found in the live checks (open):** when the customer does not say which account to pay from, the assistant may pick one itself instead of asking; the approval still shows the account, so nothing moves without consent, but the automated evaluation does not catch it (a human review did). In a dispute it may describe the process in general terms that no tool supports. The free tier also has a per-minute limit: many messages in quick succession return `PROVIDER_RATE_LIMITED`.
- **Review:** three fictional reviewers chosen from a list, with no sign-in, so anyone can act as any of them; a reviewer approves their own review once it agrees with an independent one (labelled as a simplified workflow). The model-based comparison of similar conversations has not yet been run live; offline those groups are Unavailable and block their reviews from gold. Conversations that each have two reviewers are not compared with each other. Calibration shows N/A until evaluated conversations are approved, and no seeded case is in the holdout split.
- **Live testing budget:** at most 20 live runs per UTC day, 5 per batch, 2 at a time, 40 model calls and 8 minutes per run. Offline replay covers only the two card-payment scenarios and has no judge, so its runs are evaluated as INCOMPLETE.
- **Dashboard data:** pre-production (320 conversations) and production (30 simulated days, 385 conversations) are scripted and illustrative, with faults planted on purpose; they are labelled on every screen. Thresholds are demo values, not a bank's release criteria. Alerts describe what was observed and suggest checks; they do not identify causes, and nothing is rolled back automatically.
- **Seeded review cases:** the three cases are generated by an offline script and labelled as such. They are not live runs.
- **Evaluation versions:** conversations scored before `eval-2.0` keep their result and are marked as older logic. The dashboards can re-evaluate the illustrative data offline; executed live runs keep their older result until someone evaluates them again in Trace & Evaluation, which calls the judge model.
- **Scale:** built and measured for demo scale (about 700 conversations: API responses 6–121 ms). There is no authentication; run it locally only.

## License

MIT. See [LICENSE](LICENSE).
