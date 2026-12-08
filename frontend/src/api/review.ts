import { failureMessage } from "./http";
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
  status: "not_started" | "draft" | "submitted" | "approved";
  revision: number;
  payload: ReviewPayload;
  submitted_at: string | null;
  approved_at: string | null;
  updated_at: string | null;
  annotation_id?: string | null;
  reviewer_id?: string;
  rubric_version?: string | null;
  /** Returned by submit: where the review stands with the Consistency Agent (Phase 16). */
  consistency?: ReviewConsistency | null;
}

/** The fictional reviewers of the proof of concept (no sign-in). The same list as the backend's reviewers.py. */
export const REVIEWERS = [
  { id: "reviewer-a", name: "Avery Chen (fictional)" },
  { id: "reviewer-b", name: "Blake Morgan (fictional)" },
  { id: "reviewer-c", name: "Casey Rivera (fictional)" },
  { id: "demo-reviewer", name: "Demo reviewer (before Phase 16)" },
] as const;
export type ReviewerId = (typeof REVIEWERS)[number]["id"];
const REVIEWER_KEY = "agentiq.reviewer";

export function reviewerName(id: string): string {
  return REVIEWERS.find((r) => r.id === id)?.name ?? id;
}

/** The reviewer chosen on this device, shared by the Annotation and Annotation Consistency tabs. */
export function loadReviewer(): ReviewerId {
  try {
    const stored = window.localStorage.getItem(REVIEWER_KEY);
    if (REVIEWERS.some((r) => r.id === stored)) return stored as ReviewerId;
  } catch { /* storage unavailable: use the default */ }
  return "reviewer-a";
}

export function saveReviewer(id: ReviewerId) {
  try { window.localStorage.setItem(REVIEWER_KEY, id); } catch { /* not persisted */ }
}

export type ConsistencyStatus = "consistent" | "inconsistent" | "pending" | "unavailable" | "resolved";

/** One review's standing, metric by metric. Gold needs every compared metric consistent or resolved. */
export interface ReviewConsistency {
  annotation_id: string;
  eligible: boolean;
  stale: boolean;
  reasons: string[];
  metrics: Record<string, { status: ConsistencyStatus; label: string; groups: { group_id: string; status: ConsistencyStatus }[] }>;
  run_id: string | null;
  config_version: number;
  checked_at: string | null;
}

export interface OtherReviews {
  count: number;
  /** False until this reviewer has submitted: other reviewers' ratings stay hidden so each review is independent. */
  visible: boolean;
  reviews: (ReviewState & { reviewer_name: string })[];
}

/** Newest gold version of a conversation, as shown next to its review. */
export interface GoldSummary {
  gold_id: string;
  version: number;
  human_verdict: "pass" | "fail";
  approved_at: string;
  versions: number;
}

export interface ReviewCounts {
  total: number;
  not_started: number;
  draft: number;
  submitted: number;
  approved: number;
}

export interface ReviewQueueItem {
  conversation_id: string;
  case_key: string | null;
  title: string;
  scenario_id: string;
  conversation_status: string;
  fixture_label: string | null;
  runtime_mode?: string;
  environment?: string;
  review_status: ReviewState["status"];
  review_revision: number;
  gold_versions: number;
  /** Submitted or approved reviews by any reviewer. */
  submitted_reviews?: number;
}

export interface CaseDetail {
  conversation_id: string;
  title: string;
  scenario_id: string;
  conversation_status: string;
  fixture_label: string | null;
  runtime_mode?: string;
  environment?: string;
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
  reviewer_id?: string;
  other_reviews?: OtherReviews;
  consistency?: ReviewConsistency | null;
  gold: GoldSummary | null;
  metric_labels: Record<string, string>;
  error_labels: Record<string, string>;
  automated?: {
    verdict: string;
    critical_failure: boolean;
    judge_mode: string;
    evaluator_version?: string;
    rubric_version?: string;
    /** False when it was made by an older evaluator than the one now running. */
    current_logic?: boolean;
    /** score: the judge's 1-5 score for Relevance and Tone; null for rule checks. */
    metrics: { metric_key: string; status: string; score: number | null; reason: string; method?: string;
               evidence_refs?: string[] }[];
  } | null;
}

export class ReviewApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly problems: string[] = [],
    readonly currentRevision: number | null = null,
    readonly consistency: ReviewConsistency | null = null,
  ) {
    super(message);
  }
}

export async function request<T>(path: string, method: "GET" | "POST" | "PUT", body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? {};
    throw new ReviewApiError(
      detail.message ?? failureMessage(response.status),
      detail.code ?? "REQUEST_FAILED",
      response.status,
      Array.isArray(detail.problems) ? detail.problems : [],
      typeof detail.current_revision === "number" ? detail.current_revision : null,
      detail.consistency ?? null,
    );
  }
  return data as T;
}

export const seedReview = () => request<{ created: string[] }>("/api/review/seed", "POST");

// Every review call names its reviewer (Phase 16). A reviewer can only ever write their own review.
const who = (reviewer: string) => `reviewer=${encodeURIComponent(reviewer)}`;
const caseUrl = (id: string, action = "") => `/api/review/cases/${encodeURIComponent(id)}${action}`;

export async function listReviewCases(reviewer: string = loadReviewer()): Promise<{ cases: ReviewQueueItem[]; counts: ReviewCounts }> {
  return request(`/api/review/cases?${who(reviewer)}`, "GET");
}

export const getReviewCase = (id: string, reveal = false, reviewer: string = loadReviewer()) =>
  request<CaseDetail>(`${caseUrl(id)}?${reveal ? "reveal=true&" : ""}${who(reviewer)}`, "GET");

export const saveReviewDraft = (id: string, baseRevision: number, payload: ReviewPayload, reviewer: string = loadReviewer()) =>
  request<ReviewState>(`${caseUrl(id, "/draft")}?${who(reviewer)}`, "PUT", { base_revision: baseRevision, ...payload });

/** Submitting also runs the consistency check for this review; the answer says where it stands. */
export const submitReview = (id: string, baseRevision: number, reviewer: string = loadReviewer()) =>
  request<ReviewState>(`${caseUrl(id, "/submit")}?${who(reviewer)}`, "POST", { base_revision: baseRevision });

export const reopenReview = (id: string, baseRevision: number, reviewer: string = loadReviewer()) =>
  request<ReviewState>(`${caseUrl(id, "/reopen")}?${who(reviewer)}`, "POST", { base_revision: baseRevision });

export interface ApproveResult {
  created: boolean;
  gold: { gold_id: string; version: number; human_verdict: "pass" | "fail" };
  review: ReviewState;
}

/** Approve a submitted review: creates its immutable gold record. The backend refuses it (CONSISTENCY_BLOCKED) unless
 * the review passed the annotation consistency check. */
export const approveReview = (id: string, baseRevision: number, reviewer: string = loadReviewer()) =>
  request<ApproveResult>(`${caseUrl(id, "/approve")}?${who(reviewer)}`, "POST", { base_revision: baseRevision });

export function emptyPayload(metricKeys: string[]): ReviewPayload {
  return {
    ratings: Object.fromEntries(metricKeys.map((k) => [k, { result: null, score: null, reason: null }])),
    error_labels: [],
    severity: null,
    expected_correction: null,
    comment: null,
  };
}

export type Agreement = "agree" | "disagree" | "not_comparable";

/** Whether the reviewer and the automated evaluation reached the same result for one metric. Neither is assumed to
 * be right: a disagreement is a case to look at. No result on either side cannot be compared. */
export function agreement(human: ReviewResult | null | undefined, automated: string): Agreement {
  if (!human || !["pass", "fail", "na"].includes(automated)) return "not_comparable";
  return human === automated ? "agree" : "disagree";
}

/** The reviewer's verdict on the agent: fail if any metric was failed (the same rule the gold record uses). */
export function reviewerVerdict(payload: ReviewPayload): "pass" | "fail" | null {
  const results = Object.values(payload.ratings).map((r) => r.result);
  if (results.includes("fail")) return "fail";
  return results.every((r) => r !== null) ? "pass" : null;
}
