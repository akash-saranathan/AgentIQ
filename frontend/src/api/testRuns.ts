import { failureMessage } from "./http";
export type RunMode = "live_model" | "offline_fixture";
export type RunStatus = "queued" | "running" | "completed" | "stopped" | "failed";

export interface RunEvent {
  /** Stable ID "<run_id>:<seq>", used to resume a stream and to drop duplicates. */
  id: string;
  seq: number;
  type: "run_started" | "stage" | "message" | "tool_started" | "tool_finished" | "evaluation_started"
    | "evaluation_finished" | "run_terminal";
  data: Record<string, unknown>;
  created_at: string;
}

export interface TestRun {
  id: string;
  batch_id: string;
  position: number;
  config_id: string;
  config_version: number;
  run_ref: string;
  scenario_id: string;
  run_mode: RunMode;
  status: RunStatus;
  stop_reason: string | null;
  customer_claim: string | null;
  error_code: string | null;
  stop_requested: boolean;
  exchanges: number;
  model_calls: number;
  conversation_id: string | null;
  evaluation_id: string | null;
  verdict: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  events?: RunEvent[];
}

export interface TestBatch {
  batch_id: string;
  config_id: string;
  config_version: number;
  /** Name of the test customer version that ran. */
  config_name: string | null;
  run_ref: string;
  run_mode: RunMode;
  requested_runs: number;
  concurrency: number;
  created_at: string;
  finished: number;
  counts: Record<RunStatus, number>;
  verdicts: Record<string, number>;
  runs: TestRun[];
}

export interface RunOptions {
  live_available: boolean;
  judge_available: boolean;
  customer_model: string | null;
  agent_model: string | null;
  offline_scenarios: string[];
  budget: {
    live_runs_per_day: number;
    live_runs_used_today: number;
    live_runs_left_today: number;
    max_runs_per_batch: number;
    max_concurrency: number;
    max_model_calls_per_run: number;
    run_timeout_s: number;
  };
}

export class RunApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number) {
    super(message);
  }
}

async function request<T>(path: string, method: "GET" | "POST" = "GET", body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? {};
    throw new RunApiError(typeof detail.message === "string" ? detail.message : failureMessage(response.status),
      detail.code ?? "REQUEST_FAILED", response.status);
  }
  return data as T;
}

const base = "/api/test-runs";

export const getRunOptions = () => request<RunOptions>(`${base}/options`);
export const startRuns = (body: { config_id: string; version?: number; runs?: number; run_mode: RunMode }) =>
  request<TestBatch>(base, "POST", body);
export const listBatches = (limit = 5) => request<{ batches: TestBatch[] }>(`${base}/batches?limit=${limit}`);
export const getBatch = (batchId: string) => request<TestBatch>(`${base}/batches/${encodeURIComponent(batchId)}`);
export const getRun = (runId: string) => request<TestRun>(`${base}/${encodeURIComponent(runId)}`);
export const stopRun = (runId: string) => request<TestRun>(`${base}/${encodeURIComponent(runId)}/stop`, "POST");
export const stopBatch = (batchId: string) =>
  request<TestBatch>(`${base}/batches/${encodeURIComponent(batchId)}/stop`, "POST");
/** Server-Sent Events URL. The server resumes after the later of `after` and the browser's Last-Event-ID. */
export const runEventsUrl = (runId: string, after: number) =>
  `${base}/${encodeURIComponent(runId)}/events?after=${after}`;

export const STOP_REASON_TEXT: Record<string, string> = {
  customer_done: "The test customer said it was finished",
  max_exchanges: "Reached the exchange limit",
  cancelled: "Stopped by you",
  timeout: "Took longer than the time limit",
  budget_exhausted: "Reached the model-call budget",
  customer_error: "The test customer's model failed",
  error: "An unexpected error",
  interrupted: "The server restarted during the run",
};
