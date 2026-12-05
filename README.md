# AgentIQ — Agent Evaluation & Data Annotation Platform

AgentIQ is a locally runnable platform for testing, evaluating and reviewing AI agents. The worked example is a consumer-banking assistant that uses deterministic bank tools, requires explicit customer approval before any money moves, and records every step for audit.

> **All data is synthetic.** This project is not connected to any bank.

**Status:** Phases 0–6 are built. The live-model checks are partly complete, and Phases 7–14 have not started. See [Implementation status](docs/IMPLEMENTATION_STATUS.md) for the evidence and [Decisions](docs/DECISIONS.md) for the design choices.

## Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration (optional live model)](#configuration-optional-live-model)
- [Running the application](#running-the-application)
- [Testing](#testing)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)
- [License](#license)

## Features

| Screen | Description |
|---|---|
| Banking Agent | Conversational assistant backed by deterministic bank tools. Payments and transfers execute only after an explicit yes/no approval from the customer. |
| Trace & Evaluation | Ordered trace of every conversation step, including tool calls, guard decisions and state changes. Runs an eight-metric evaluation with a verdict and cited evidence. |
| Annotation & Gold | Human review of completed conversations: ratings, error labels, comments, saved drafts and submission. Three illustrative cases are seeded. |
| Test Agent Studio, Live Testing, Pre-production, Production Monitoring | Planned screens. Each shows the phase that will build it. |

## Prerequisites

- Python 3.11 or later (developed on 3.12.2)
- Node.js 22.12 or later (developed on 22.11.0; Vite prints a warning below 22.12, but builds and tests run)
- Commands below are for Windows PowerShell. On macOS or Linux, use the same commands without `.ps1`.

## Installation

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

## Configuration (optional live model)

The application runs without a model key. In that case the assistant reports that the model is not configured, and evaluations finish as INCOMPLETE because the judge is unavailable.

To enable the live model, copy `.env.example` to `.env` in the repository root and set:

```text
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=your-key-here
```

`.env` is git-ignored. The API key is never returned by any endpoint. The backend reads `.env` at startup, so restart it after editing the file.

## Running the application

Run these in two terminals from the repository root:

```powershell
# Terminal 1: backend (applies database migrations on start)
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: frontend (proxies /api to port 8000)
cd frontend
npm run dev
```

Open <http://127.0.0.1:5173>. The header shows `API: ok` when the backend is reachable.

## Testing

```powershell
# Backend (repository root, virtual environment active).
# Uses scripted doubles, so it makes no key or model calls.
python -m pytest

# Frontend (from frontend/)
npm run typecheck
npm run lint
npx vitest run
npm run build

# End-to-end browser tests (backend must be running on port 8000)
npx playwright test
```

Live checks (a real model conversation, a payment approval and the live judge) are not part of these commands. They require a key and are recorded as partial or blocked in the status log.

## Repository layout

```text
backend/app/agents/         Agent loop, provider interface, Gemini adapter, tool declarations
backend/app/domain/         Deterministic bank data, tools, money handling, consent (P-001)
backend/app/observability/  Trace recording, redaction, state diffs
backend/app/evaluation/     Eight-metric evaluation: rules, judge, verdict
backend/app/annotation/     Human review: seeded cases, queue, revisions
backend/app/api/            HTTP routes for chat, trace, evaluation and review
backend/app/storage/        SQLite connection and migrations (0001–0006)
backend/tests/              pytest unit and integration tests
frontend/src/               React and TypeScript application
frontend/e2e/               Playwright browser tests
docs/                       Plan, status and decisions
artifacts/                  Screenshots and test logs, cited as evidence in the status log
```

## Documentation

- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)
- [Decisions and assumptions](docs/DECISIONS.md)

## Known limitations

- **Live model:** one live balance question has run end to end. A live payment approval and the live judge have not yet been run.
- **Browser tests:** the trace and review screens have no browser tests yet. The shell's browser tests were last run after Phase 3.
- **Review:** a single reviewer identity. No gold dataset, export or calibration yet (Phase 7).
- **Not yet built:** Test Agent Studio, live agent-to-agent testing, pre-production readiness and production monitoring (Phases 8–11).
- **Seeded review cases:** the three cases are generated with the offline scripted model and labelled as such. They are not live runs.

## License

MIT. See [LICENSE](LICENSE).
