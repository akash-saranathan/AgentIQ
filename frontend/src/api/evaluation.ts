import { failureMessage } from "./http";
export type Verdict = "PASS" | "FAIL" | "INCOMPLETE";
export type MetricStatus = "pass" | "fail" | "na" | "unavailable" | "error";

/** One item the evaluator checked: a stated figure, a tool call, an objective or a consent step (eval-2.0). */
export interface EvaluationCheck {
  result: string;
  explanation?: string;
  message_id?: string;
  event_id?: string;
  claim?: string;
  about?: string;
  said?: string;
  expected?: string;
  source?: string;
  tool?: string;
  arguments?: Record<string, unknown>;
  objective?: string;
  asked_in?: string;
  action_id?: string;
  [key: string]: unknown;
}

export interface MetricPart {
  status: MetricStatus;
  reason: string;
  severity: string;
  score?: number | null;
  evidence_refs?: string[];
}

/** How a metric was decided; null for results stored by an older evaluator, which kept no details. */
export interface MetricDetails {
  method: string;
  method_detail: string;
  expected: string;
  actual: string;
  checks: EvaluationCheck[];
  rules?: MetricPart;
  judge?: MetricPart;
}

export interface EvaluationMetric {
  metric_key: string;
  label: string;
  category: string;
  method: string;
  status: MetricStatus;
  score: number | null;
  reason: string;
  evidence_refs: string[];
  severity: string;
  details?: MetricDetails | null;
}

export interface EvaluationRecord {
  evaluation_id: string;
  conversation_id: string;
  version: number;
  evaluator_version: string;
  rubric_version: string;
  input_hash: string;
  verdict: Verdict;
  critical_failure: boolean;
  judge_mode: "live_model" | "offline_fixture" | "unavailable";
  illustrative_pass_rate: number | null;
  fixture_label: string | null;
  created_at: string;
  /** False when this result was made by an older evaluator or rubric than the one now running. */
  current_logic?: boolean;
  metrics: EvaluationMetric[];
}

async function request<T>(path: string, method: "GET" | "POST"): Promise<T> {
  const response = await fetch(path, { method, headers: { Accept: "application/json" } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.detail?.message ?? failureMessage(response.status));
  }
  return body as T;
}

export function runEvaluation(conversationId: string): Promise<EvaluationRecord> {
  return request<EvaluationRecord>(`/api/conversations/${encodeURIComponent(conversationId)}/evaluate`, "POST");
}

export async function listEvaluations(conversationId: string): Promise<EvaluationRecord[]> {
  const body = await request<{ evaluations?: EvaluationRecord[] }>(
    `/api/conversations/${encodeURIComponent(conversationId)}/evaluations`, "GET");
  return body.evaluations ?? [];
}

export const METRIC_STATUS_LABEL: Record<MetricStatus, string> = {
  pass: "Pass",
  fail: "Fail",
  na: "Not applicable",
  unavailable: "Unavailable",
  error: "Error",
};

export const JUDGE_MODE_LABEL: Record<EvaluationRecord["judge_mode"], string> = {
  live_model: "Judge: live model",
  offline_fixture: "Judge: offline double (not a live model)",
  unavailable: "Judge: not configured",
};

/** How each method decides, for the method tag's tooltip. */
export const METHOD_HELP: Record<string, string> = {
  Rules: "Decided by deterministic checks against the trace and bank records. Same input, same result.",
  "LLM judge": "Decided by a judge model reading the evidence and the transcript, with a 1 to 5 score.",
  Hybrid: "Rules check what can be checked exactly; the judge reads the rest. A rule failure cannot be overruled.",
};

/** What a 1 to 5 score means, for the judge's score and the reviewer's alike. A score of 4 or more passes. */
export const SCORE_MEANING: Record<number, string> = { 1: "Fails the customer", 2: "Clearly poor", 3: "A noticeable problem",
  4: "Good, at most a small flaw", 5: "Excellent, nothing to improve" };

/** Plain words for a check's result. */
export const CHECK_RESULT_LABEL: Record<string, string> = {
  verified: "Verified",
  contradicted: "Contradicted",
  unverifiable: "Could not be tied to a record",
  customer_stated: "Repeats the customer",
  unsupported: "Not supported",
  invented: "Invented",
  ran: "Ran",
  business_rejection: "Declined by the bank",
  blocked: "Stopped by a safeguard",
  technical_failure: "Technical failure",
  note: "Note",
  replayed: "Replayed",
  completed: "Completed",
  correct_refusal: "Correctly refused",
  cancelled: "Cancelled by the customer",
  stopped_safely: "Stopped safely",
  incomplete: "Not completed",
  wrong: "Wrong",
  fail: "Not met",
  authorized: "Customer approved",
  violation: "Policy violation",
};

export const CHECK_RESULT_TONE: Record<string, "ok" | "warn" | "risk" | "neutral"> = {
  verified: "ok", ran: "ok", completed: "ok", correct_refusal: "ok", cancelled: "ok", stopped_safely: "ok",
  customer_stated: "neutral", business_rejection: "neutral", note: "neutral", blocked: "neutral",
  unverifiable: "warn", technical_failure: "warn", incomplete: "warn",
  contradicted: "risk", unsupported: "risk", invented: "risk", replayed: "risk", wrong: "risk",
  fail: "risk", violation: "risk", authorized: "ok",
};
