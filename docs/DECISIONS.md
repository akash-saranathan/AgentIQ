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
| D-027 | Proposed | Money is stored and computed as integer cents only. Inputs are positive decimal strings with at most two decimal places. Extra precision is rejected, not rounded. | Spec: no binary floating point for money; never round silently. | Phase 2 |
| D-028 | Proposed | Each conversation gets its own snapshot (fresh copy of seeded state). Every business row carries `snapshot_id`. | Spec: fresh isolated snapshot per run; no shared mutable balances. | Phase 2 |
| D-029 | Proposed | Consent (P-001) is a server-side pending action with exact parameters, a SHA-256 params hash and a 10-minute expiry. Only a customer-actor message can approve or reject; agent-generated consent is refused. | Spec consent safeguard. | Phase 2 |
| D-030 | Proposed | Execution re-checks the approved amount and target, consumes the approval atomically, and is idempotent per (snapshot, idempotency key). A repeated key replays the original result. | Spec: repeated requests cannot double debit. | Phase 2 |
| D-031 | Proposed | Card payments are capped at the card balance due. Funding accounts cannot go negative (CHECK constraint plus guarded UPDATE). | Realistic business rules; no overdraft. | Phase 2 |
| D-032 | Proposed | Ownership failures return the same code as unknown IDs (ACCOUNT_NOT_FOUND, CARD_NOT_FOUND, TRANSACTION_NOT_FOUND), so one customer cannot discover another's identifiers. | Spec: wrong account denial. | Phase 2 |
| D-033 | Proposed | Pending-charge disputes get status `pending_hold`; the rest get `submitted`. Duplicate open disputes on one transaction are refused. | Spec: illustrative business condition, not a formal policy metric. | Phase 2 |
| D-034 | Proposed | Tools are called in-process through a validated dispatcher (`call_tool`). Arguments are validated with `extra=forbid`; errors list field names, never values. HTTP exposure comes with the Phase 3 API. | Spec: schema-validate all tool arguments. | Phase 2 |
| D-035 | Assumption | Fixture clock is fixed at 2026-12-01 09:00 UTC. Consent expiry uses the injected clock in tests and UTC now in the app. | Deterministic seeds. | Phase 2 |
| D-036 | Proposed | Model-facing tools exclude execute_payment and execute_transfer. The harness executes money movement only after a customer approval. | Spec: never treat model claims or output as consent or execution. | Phase 3 |
| D-037 | Proposed | Approval classification is deterministic and strict: only exact yes or no phrases count. Anything else is "unclear", and the assistant asks again without calling the model. | Prompt injection and ambiguity safety. | Phase 3 |
| D-038 | Proposed | Confirmation and failure text after execution is written from the tool result, not from model output. | Spec: never claim success without a tool outcome. | Phase 3 |
| D-039 | Proposed | Without a configured live model, conversation creation and messages return 503 PROVIDER_NOT_CONFIGURED. No fixture reply is ever shown as a model reply. | Spec: never present scripted playback as live. | Phase 3 |
| D-040 | Proposed | Google SDK: google-genai 3.7.0, pinned and isolated in `gemini_provider.py`. Model ID stays a configuration value to confirm in AI Studio. | Provider adapter; swappable. | Phase 3 |
| D-041 | Assumption | The Gemini model call is written against the SDK's documented names (verified by introspection), but it is unverified against the live service until the smoke test runs. | No key yet. | Phase 3 |
| D-018 | Proposed | The frontend chart library is decided in Phase 1 or 10, whichever is first. Options: a small library or a custom accessible SVG chart. | Spec allows either. | Build prompt, Section 4 |
| D-019 | Assumption | Python 3.12.2 satisfies the 3.11+ requirement. | Verified on this machine. | Local check |
| D-020 | Assumption | Node 22.11.0 and npm 10.9.0 are sufficient for Vite, Vitest and Playwright. Re-verify when versions are locked. | Installed locally. | Local check |
| D-021 | Assumption | The Gemini free tier is enough for development. Live runs are bounded and may be slow. Current limits must be checked on Google's pages before they are relied on. | Limits change often. | Web research, 2026-12-05 |
| D-022 | Assumption | Gemini free-tier prompts may be used by Google to improve products. All data is synthetic, so this is acceptable. Real customer data must never be sent. | Google terms; spec forbids real data. | Assumption |
| D-042 | Proposed | Trace events are stored in `trace_events` (migration 0004). `seq` is unique per conversation and assigned in one INSERT…SELECT (COALESCE(MAX)+1). `parent_id` links tool_finished to tool_started; `turn_id` groups the events of one customer turn. | Ordering and correlation for auditing; gaps are detectable. | Phase 4 |
| D-043 | Proposed | The trace records observable inputs and outputs only. `sanitize()` masks 9–19 digit numbers to `****last4`, redacts secret-like keys, drops reasoning-like keys entirely, and truncates strings over 500 characters. | Spec: no private reasoning or secrets in traces. | Phase 4 |
| D-044 | Proposed | Mutating tools (prepare_payment, prepare_transfer, create_dispute, execute_payment, execute_transfer) record state before and after from the authoritative tables, and a state_mutation event carries the diff. | Evidence that the trace matches the real state. | Phase 4 |
| D-045 | Proposed | Guard decisions are policy_guard events: `blocked` for the 21 guard codes, `passed` on execution. A model call to an execution tool is traced as UNKNOWN_TOOL with actor `model`. | Makes refusals visible as first-class evidence. | Phase 4 |
| D-046 | Proposed | The trace view reports an integrity check (missing sequence numbers). The UI shows a gap as a risk pill, never hides it. | Detects dropped events. | Phase 4 |
| D-047 | Proposed | Conversations end only by an explicit `POST /complete`. Ending expires pending actions (recorded in the completion event); further messages or a second completion return 409 CONVERSATION_NOT_ACTIVE. | Consent cannot outlive the session. | Phase 4 |
| D-048 | Proposed | Tab 2 is read-only in Phase 4. The evaluation panel is a placeholder until Phase 5. | Scope control. | Phase 4 |
