# Implementation Plan

Source of truth: `AGENT_EVALUATION_BUILD_PROMPT.md` (v2.0). Decisions are in `docs/DECISIONS.md`. Status is in `docs/IMPLEMENTATION_STATUS.md`.

## 1. Starting point (Phase 0 inspection)

- Repository state: greenfield. Tracked files are the two specs and `LICENSE` (MIT, 2026). No application code, package manifests, lockfiles, tests or env templates exist.
- Branch: `agentiq-agent-evaluation-platform`, created from `main`.
- Local tools: Python 3.12.2, Node v22.11.0, npm 10.9.0. Project venv: `.venv/` (pip 24.0).
- Baseline lint, typecheck, test and build: **not applicable**, because no project exists yet.

## 2. Architecture

```mermaid
flowchart LR
  H[Human customer] --> A[Agent 1: Banking assistant]
  S[Agent 2: Synthetic customer] <--> A
  A --> T[Deterministic banking tools]
  T --> B[(Isolated simulated bank state)]
  A --> R[(Conversation and event repository)]
  T --> R
  S --> R
  R --> E[Hybrid evaluation engine]
  R --> N[Human annotation]
  N --> G[(Approved gold records)]
  G --> C[Optional evaluator calibration]
  E --> D[Pre-production and production analytics]
  C --> D
```

Layout (adapted from spec Section 4):

```text
frontend/src/{pages,components,api,types,styles,tests}/
backend/app/{api,domain,tools,agents,evaluation,annotation,orchestration,analytics,storage}/
backend/tests/{unit,integration,fixtures}/
e2e/
docs/          IMPLEMENTATION_PLAN, IMPLEMENTATION_STATUS, DECISIONS, DEMO_SCRIPT, DATA_DICTIONARY
artifacts/screenshots/
.env.example
README.md
```

## 3. Dependency order

Each phase depends on the phases before it. Phases 6–7 and 10–11 can use seeded data before Phase 9 (live runs) exists.

| Order | Phase | Depends on | Needs API key |
|---|---|---|---|
| 0 | Discovery and plan | — | No |
| 1 | Shell, UI system, DB, health | 0 | No |
| 2 | Deterministic banking env and tools | 1 | No |
| 3 | Agent 1 chatbot (Tab 1) | 2 | Smoke test only |
| 4 | Observability and traces (Tab 2a) | 3 | No |
| 5 | Hybrid evaluation engine (Tab 2b) | 4 | Judge smoke test only |
| 6 | Annotation workspace (Tab 3a) | 5 | No |
| 7 | Gold dataset (Tab 3b) | 6 | No |
| 8 | Test Agent Studio (Tab 4) | 1 | No |
| 9 | Live testing and batch (Tab 5) | 3, 5, 8 | Yes |
| 10 | Pre-production dashboard (Tab 6) | 5, 7 | No |
| 11 | Production monitoring (Tab 7) | 5, 7 | No |
| 12 | End-to-end integration and polish | 1–11 | Optional |
| 13 | Testing, security, performance | 12 | Opt-in smoke only |
| 14 | Final delivery and docs | 13 | Evidence only |

## 4. Requirements traceability matrix

Requirements are from the build prompt. "Phase" is where it is built and verified.

| Requirement | Tab | Component / API | Test | Phase |
|---|---|---|---|---|
| Seven tabs, real routing, accessible navigation | All | Shell, router | Browser E2E, console check | 1 |
| Health endpoint, DB migration, env template | — | `GET /api/health`, migrations | Integration | 1 |
| Five banking flows with multi-turn examples | 1 | Scenarios, fixtures | E2E, fixture tests | 2, 3 |
| Deterministic tools and P-001 consent | 1 | Tool layer, consent service | Unit, integration (A02) | 2 |
| Chat, memory, bounded tool loop | 1 | `POST /api/conversations/{id}/messages` | Unit with doubles, live smoke (A01) | 3 |
| Complete observable traces | 2 | `GET /api/conversations/{id}/trace` | Trace tests (A03) | 4 |
| Eight metrics, hybrid grading, critical override | 2 | `POST /api/conversations/{id}/evaluations` | Evaluation tests (A04) | 5 |
| Human ratings, tags, comments, persistence | 3 | `/api/annotations*` | Browser E2E, DB reload (A05) | 6 |
| Gold approval, versioned, immutable | 3 | `POST /api/annotations/{id}/approve`, `GET /api/gold` | Approval tests (A06) | 7 |
| Configurable Agent 2 | 4 | `POST /api/test-agent-configs` | Config tests (A07) | 8 |
| Genuine alternating calls, SSE, stop, batch | 5 | `/api/test-runs*` | Orchestrator tests, live smoke (A08) | 9 |
| Pre-production readiness from stored rows | 6 | `GET /api/analytics/preprod` | Aggregate tests (A09) | 10 |
| Simulated production with threshold alerts | 7 | `GET /api/analytics/production` | Seed math tests (A10) | 11 |
| Connected screens, accessible, no dead controls | All | — | E2E, screenshots (A11) | 12 |
| Reproducible setup, honest evidence | — | README, status log | Clean setup run (A12) | 14 |

## 5. Test strategy

- **Backend:** pytest unit tests and integration tests. Provider calls use deterministic doubles, so tests never need a key.
- **Frontend:** Vitest for components and API hooks.
- **Browser:** Playwright E2E across the connected paths in Phase 12.
- **Live checks:** opt-in only, with bounded cost. Each is marked as live (real model), offline fixture or blocked, and never presented as the other.
- **Evidence:** test runs are recorded in `IMPLEMENTATION_STATUS.md` with command, exit code and pass/fail/skip counts.

## 6. Known blockers and risks

| ID | Blocker or risk | Effect | Action |
|---|---|---|---|
| B-001 | No `LLM_API_KEY` yet | Live checks in Phases 3, 5, 9 blocked | Add key to `.env` in Phase 3. Offline work continues. |
| B-002 | Gemini free-tier limits are low and unverified | Live runs slow or capped | Check Google pages in Phase 3. Keep runs bounded. |
| B-003 | Current Gemini model ID not confirmed | Adapter config may be wrong | Confirm the model ID in AI Studio in Phase 3. |
| R-001 | Build prompt and Technical Design conflict | Scope confusion | Resolved by D-001; Technical Design is background only. |
| R-002 | Playwright browser download is large | Slow Phase 12 setup | One-time cost; acceptable. |
