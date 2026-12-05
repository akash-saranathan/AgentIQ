# AgentIQ — Agent Evaluation & Data Annotation Platform

A fictional, locally runnable demo of how a bank could evaluate, annotate, test and monitor AI agents. Consumer banking is the example under evaluation. **All data is synthetic. This is not an official Chase/JPMC application and is not connected to any bank.**

Status: Phase 1 (shell) — see [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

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

Create `.env` from `.env.example` only when you need the live model (Phase 3 onward). Phase 1 needs no key.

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
# Backend (from repo root, venv active)
python -m pytest

# Frontend (from frontend/)
npm run typecheck
npm run lint
npx vitest run
npm run build

# End-to-end (backend must be running on port 8000)
npx playwright test
```

## Repository layout

```text
backend/app/        FastAPI app, config, SQLite storage and migrations
backend/tests/      pytest unit and integration tests
frontend/src/       React + TypeScript shell (seven tabs, shared components)
frontend/e2e/       Playwright browser tests
docs/               Plan, status, decisions
artifacts/          Screenshots and test output
```

## Limitations (Phase 1)

- Seven tabs exist, but only the shell is built. Each tab says which phase will implement it.
- The database has only foundation metadata; domain tables arrive in Phase 2.
- No LLM calls are made yet.
