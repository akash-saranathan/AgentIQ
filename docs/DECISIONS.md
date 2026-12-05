# Decisions and Assumptions

Status legend: **Confirmed** (from the build prompt or the user), **Proposed** (default chosen in Phase 0, reversible), **Assumption** (unverified).

| ID | Type | Decision | Reason | Source |
|---|---|---|---|---|
| D-001 | Confirmed | Build from `AGENT_EVALUATION_BUILD_PROMPT.md` (v2.0). `AgentIQ_Technical_Design.md` (v1.0) is background only. | Newer and more detailed; the user chose it. | User, 2026-12-05 |
| D-002 | Confirmed | Work on one branch: `agentiq-agent-evaluation-platform`. No per-phase branches. | User instruction. | User |
| D-003 | Confirmed | Python 3.11+ backend (FastAPI, Pydantic, pytest) in a project venv at `.venv/`. | Spec Section 4. | Build prompt |
| D-004 | Confirmed | Frontend: React + TypeScript + Vite; tests with Vitest; browser E2E with Playwright. | Spec Section 4. | Build prompt |
| D-005 | Confirmed | Storage: SQLite behind a repository layer, with migrations. | Spec Section 4. | Build prompt |
| D-006 | Confirmed | Live updates via server-sent events (SSE). No Redis, queue or other infrastructure. | Spec Section 4. | Build prompt |
| D-007 | Confirmed | No Kubernetes, Redis, vector database, MCP/A2A or distributed queue. | Spec Section 4 and scope. | Build prompt |
| D-008 | Confirmed | LLM provider: Google Gemini (free tier where possible). Provider access sits behind an adapter so the model can be swapped. | User chose Gemini. | User, 2026-12-05 |
| D-009 | Confirmed | Live model calls are required only in Phases 3, 5 (judge only) and 9; everything else runs offline. Missing key = live check marked BLOCKED, never faked. | Spec Sections 3 and 1. | Build prompt |
| D-010 | Proposed | Secrets go in `.env` (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, optional judge model). `.env` is git-ignored; `.env.example` holds placeholders only. | Keeps keys server-only. | Build prompt, Section 4 |
| D-011 | Confirmed | Fictional brand "Meridian Bank (fictional demo)" on "AgentIQ Agent Evaluation Platform". No Chase or JPMC logos, names or claims of affiliation. | Spec requires no implied affiliation. | Build prompt, Section 0 and Phase 1 |
| D-012 | Proposed | Seven tabs, in the spec's order: Banking Agent, Trace & Evaluation, Annotation & Gold, Test Agent Studio, Live Testing, Pre-production, Production Monitoring. | Spec Section 2. | Build prompt |
| D-013 | Proposed | No RAG. Banking facts come only from deterministic, seeded tools. | The build prompt specifies deterministic tools. The Technical Design's RAG requirement is dropped. | Build prompt, Phase 2 |
| D-014 | Proposed | Payments and transfers are in scope, with the P-001 consent safeguard. No real money movement. | Build prompt Phase 2. | Build prompt |
| D-015 | Proposed | Eight evaluation metrics: factual accuracy, hallucination-free, consistency, tool trajectory, relevance, correct business outcome, policy compliance, tone and professionalism. | Spec Phase 5 table. | Build prompt |
| D-016 | Proposed | Five banking flows: transaction inquiry, transaction dispute, credit card payment, internal transfer, account inquiry. | Spec Phase 3 table. | Build prompt |
| D-017 | Proposed | Frontend and backend run as separate processes in development (Vite dev server with a proxy to FastAPI). | Simple local setup. | Phase 0 |
| D-023 | Proposed | Playwright tests live in `frontend/e2e/` (not a root `e2e/`) so the frontend TypeScript project can typecheck them. | Keeps one tsconfig and avoids module-resolution issues. | Phase 1 |
| D-024 | Proposed | Node 22.11 runs the build and tests but Vite warns below 22.12. Upgrade to 22.12+ when convenient. | Local environment. | Phase 1 |
| D-025 | Proposed | jsdom pinned to 26.1.0. jsdom 31 requires ESM from CJS, which fails on Node 22.11. | Test environment compatibility. | Phase 1 |
| D-026 | Proposed | `@rolldown/binding-win32-x64-msvc@1.3.4` installed explicitly. npm did not install this optional dependency on Windows (npm optional-dependency bug). | Vite/Vitest native binding. | Phase 1 |
| D-018 | Proposed | The frontend chart library is decided in Phase 1 or 10, whichever is first. Options: a small library or a custom accessible SVG chart. | Spec allows either. | Build prompt, Section 4 |
| D-019 | Assumption | Python 3.12.2 satisfies the 3.11+ requirement. | Verified on this machine. | Local check |
| D-020 | Assumption | Node 22.11.0 and npm 10.9.0 are sufficient for Vite, Vitest and Playwright. Re-verify when versions are locked. | Installed locally. | Local check |
| D-021 | Assumption | The Gemini free tier is enough for development. Live runs are bounded and may be slow. Current limits must be checked on Google's pages before they are relied on. | Limits change often. | Web research, 2026-12-05 |
| D-022 | Assumption | Gemini free-tier prompts may be used by Google to improve products. All data is synthetic, so this is acceptable. Real customer data must never be sent. | Google terms; spec forbids real data. | Assumption |
