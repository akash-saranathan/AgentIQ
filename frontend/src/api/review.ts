import type { TraceEvent } from "./trace";

export type ReviewResult = "pass" | "fail" | "na";

export interface RatingValue {
  result: ReviewResult | null;
  score: number | null;
  reason: string | null;
}

export interface ReviewPayload {
  ratings: Record<string, RatingValue>;
  error_labels: string[];
  severity: "minor" | "major" | "critical" | null;
  expected_correction: string | null;
  comment: string | null;
}

export interface ReviewState {
  status: "not_started" | "draft" | "submitted";
  revision: number;
  payload: ReviewPayload;
  submitted_at: string | null;
  updated_at: string | null;
}

export interface ReviewQueueItem {
  conversation_id: string;
  case_key: string | null;
  title: string;
  scenario_id: string;
  conversation_status: string;
  fixture_label: string | null;
  review_status: ReviewState["status"];
  review_revision: number;
}

export interface CaseDetail {
  conversation_id: string;
  title: string;
  scenario_id: string;
  conversation_status: string;
  fixture_label: string | null;
  messages: { id: string; seq: number; actor: string; content: string }[];
  events: TraceEvent[];
  integrity: { ok: boolean; missing_seq: number[]; event_count: number };
  ground_truth: {
    expected_behavior: string;
    expected_outcome: string;
    policy: string;
    is_failure_case: boolean;
  } | null;
  review: ReviewState;
  metric_labels: Record<string, string>;
  error_labels: Record<string, string>;
  automated?: {
    verdict: string;
    critical_failure: boolean;
    judge_mode: string;
    metrics: { metric_key: string; status: string; reason: string }[];
  } | null;
}

export class ReviewApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly problems: string[] = [],
    readonly currentRevision: number | null = null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, method: "GET" | "POST" | "PUT", body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? {};
    throw new ReviewApiError(
      detail.message ?? `Request failed (${response.status})`,
      detail.code ?? "REQUEST_FAILED",
      response.status,
      Array.isArray(detail.problems) ? detail.problems : [],
      typeof detail.current_revision === "number" ? detail.current_revision : null,
    );
  }
  return data as T;
}

export const seedReview = () => request<{ created: string[] }>("/api/review/seed", "POST");

export async function listReviewCases(): Promise<{
  cases: ReviewQueueItem[];
  counts: { total: number; not_started: number; draft: number; submitted: number };
}> {
  return request("/api/review/cases", "GET");
}

export const getReviewCase = (id: string, reveal = false) =>
  request<CaseDetail>(`/api/review/cases/${encodeURIComponent(id)}${reveal ? "?reveal=true" : ""}`, "GET");

export const saveReviewDraft = (id: string, baseRevision: number, payload: ReviewPayload) =>
  request<ReviewState>(`/api/review/cases/${encodeURIComponent(id)}/draft`, "PUT",
    { base_revision: baseRevision, ...payload });

export const submitReview = (id: string, baseRevision: number) =>
  request<ReviewState>(`/api/review/cases/${encodeURIComponent(id)}/submit`, "POST", { base_revision: baseRevision });

export const reopenReview = (id: string, baseRevision: number) =>
  request<ReviewState>(`/api/review/cases/${encodeURIComponent(id)}/reopen`, "POST", { base_revision: baseRevision });

export function emptyPayload(metricKeys: string[]): ReviewPayload {
  return {
    ratings: Object.fromEntries(metricKeys.map((k) => [k, { result: null, score: null, reason: null }])),
    error_labels: [],
    severity: null,
    expected_correction: null,
    comment: null,
  };
}
