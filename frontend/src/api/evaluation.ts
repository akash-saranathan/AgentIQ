import { failureMessage } from "./http";
export type Verdict = "PASS" | "FAIL" | "INCOMPLETE";
export type MetricStatus = "pass" | "fail" | "na" | "unavailable" | "error";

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
