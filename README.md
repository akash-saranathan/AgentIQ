# AgentIQ — Agent Evaluation & Data Annotation Platform

A locally runnable demo of how a bank could test, evaluate and review AI agents. Consumer banking is the example under evaluation. **All data is synthetic. This is not an official Chase/JPMC application and is not connected to any bank.**

Status: Phases 0–6 are built. Phase 3's live check is partial, and Phases 7–14 are not started. See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) for evidence and [docs/DECISIONS.md](docs/DECISIONS.md) for design choices.

## What works

| Tab | Screen | What it does |
|---|---|---|
| 1 | Banking Agent | Chat with the banking assistant. It calls deterministic bank tools, asks for explicit yes/no approval before any payment or transfer, and needs the live model key. |
| 2 | Trace & Evaluation | Shows every step of a conversation (messages, tool calls, guard decisions, state changes). Runs an evaluation with eight metrics, a verdict, and evidence. |
| 3 | Annotation | Human review: rate, tag and comment on completed conversations, with saved drafts and submission. Three illustrative cases are seeded. |
| 4–7 | Test Agent Studio, Live Testing, Pre-production, Production Monitoring | Placeholders. Each says which phase builds it. |

## Prerequisites

- Python 3.11+ (developed on 3.12.2)
- Node.js 22.12+ (developed on 22.11.0; Vite prints a warning below 22.12, but the build and tests run)
- Windows PowerShell commands shown below; macOS/Linux equivalents are the same without `.ps1`

## Setup (once)

```powershell
# Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt

# Frontend
cd frontend
npm ci
npx playwright install chromium
cd ..
```

## Live model key (optional)

Without a key the app still runs. Tab 1 reports that the model is not configured, and the judge in Tab 2 is marked "not configured", so evaluations come out INCOMPLETE.

To use the live model, create `.env` in the repo root (copy `.env.example`) and fill in:

```text
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=your-key-here
```

`.env` is git-ignored and the key is never returned by any API. The backend reads `.env` on start. Restart it after changing the file.

## Run

Two terminals from the repo root:

```powershell
# Terminal 1: backend (runs migrations on start)
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: frontend (proxies /api to port 8000)
cd frontend
npm run dev
```

Open http://127.0.0.1:5173. The header shows `API: ok` when the backend is running.

## Test

```powershell
# Backend (from repo root, venv active). Uses scripted doubles, so no key or model calls.
python -m pytest

# Frontend (from frontend/)
npm run typecheck
npm run lint
npx vitest run
npm run build

# End-to-end (backend must be running on port 8000)
npx playwright test
```

The live checks (a real model conversation, a payment approval, and the live judge) are not part of these commands. They need a key and are recorded as partial or blocked in the status log.

## Repository layout

```text
backend/app/agents/       Agent 1 loop, provider interface, Gemini adapter, tool declarations
backend/app/domain/       Deterministic bank data, tools, money handling, consent (P-001)
backend/app/observability/ Trace recording, redaction, state diffs
backend/app/evaluation/   Eight-metric evaluation: rules, judge, verdict
backend/app/annotation/   Human review: seeded cases, queue, revisions
backend/app/api/          HTTP routes for chat, trace, evaluation and review
backend/app/storage/      SQLite connection and migrations (0001–0006)
backend/tests/            pytest unit and integration tests
frontend/src/             React + TypeScript app (tabs, shared components)
frontend/e2e/             Playwright browser tests
docs/                     Plan, status, decisions
artifacts/                Screenshots and test logs (evidence for the status log)
```

## Limitations

- **Live model:** one live balance question has run end to end. A live payment approval and the live judge have not been run yet.
- **Browser tests:** the Tab 2 and Tab 3 pages have no browser tests yet. The shell's browser tests were last run after Phase 3.
- **Review:** one reviewer identity. No gold dataset, export or calibration yet (Phase 7).
- **Not built yet:** Test Agent Studio, live agent-to-agent testing, pre-production readiness, and production monitoring (Phases 8–11).
- **Seeded cases:** the three review cases use the offline scripted model and are labelled as such. They are not live runs.
