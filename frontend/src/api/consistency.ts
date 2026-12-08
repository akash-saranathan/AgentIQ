import { request, type ConsistencyStatus, type ReviewerId } from "./review";

/** Annotation consistency (Phase 16): agreement between human reviewers. Not the agent's "consistency" metric and
 * not evaluator calibration (human vs automated). */

export type ComparisonType = "same_conversation" | "similar_conversations";

export interface Finding { type: string; blocking: boolean; text: string }

export interface GroupMember {
  annotation_id: string;
  reviewer_id: string;
  reviewer_name: string;
  conversation_id: string;
  revision: number;
  status: string;
  rubric_version: string;
  result: "pass" | "fail" | "na" | null;
  score: number | null;
  reason: string | null;
  severity: string | null;
  error_labels: string[];
  comment: string | null;
  expected_correction: string | null;
  submitted_at: string | null;
}

export interface ConsistencyGroup {
  group_id: string;
  group_key: string;
  result_id: string;
  metric_key: string;
  metric_label: string;
  comparison_type: ComparisonType;
  conversation_ids: string[];
  scenario: string;
  rubric_version: string;
  reviewer_count: number;
  reviewers: string[];
  status: ConsistencyStatus;
  /** Calculated: reviewers choosing the most common rating / reviewers x 100. Null until a verdict is possible. */
  consistency_score: number | null;
  /** The AI model's estimate (0 to 1) for similar conversations; null for the same conversation. */
  similarity_score: number | null;
  findings: Finding[];
  observation: string;
  config_version: number;
  created_at: string;
  gold_eligible: boolean;
  members: GroupMember[];
}

export interface ConsistencyOverview {
  summary: {
    total: number; consistent: number; inconsistent: number; pending: number; unavailable: number; resolved: number;
    gold_eligible: number; overall_score: number | null; metric_comparisons: number; metrics_compared: number;
  };
  run: { run_id: string; trigger: string; config_version: number; model_calls: number; created_at: string } | null;
  stale: boolean;
  config_version: number;
  groups: ConsistencyGroup[];
  statuses: ConsistencyStatus[];
  concepts: Record<string, string>;
  model_available: boolean;
}

export interface MetricComparison {
  metric_key: string;
  comparable: boolean | null;
  similarity_score: number | null;
  comparison_reason: string;
  material_differences: string[];
  evidence_refs: string[];
  reasoning_conflict: string | null;
}

export interface Comparison {
  comparison_id: string;
  conversation_ids: string[];
  method: "rules" | "model";
  status: "compared" | "unavailable" | "error";
  reason: string | null;
  metrics: Record<string, MetricComparison>;
  model: string | null;
  prompt_version: string;
  config_version: number;
  created_at: string;
}

export interface ToolStepEvidence {
  event_id: string; tool: string; called_by: string; arguments: unknown; status: string; error_code: string | null;
  result: unknown; cited: boolean;
}

export interface Resolution {
  resolution_id: string;
  action: "reconcile" | "request_correction";
  agreed_result: "pass" | "fail" | "na" | null;
  reviewer_ids: string[];
  reason: string;
  resolved_by: string;
  resolved_by_name: string;
  result_before_id: string;
  result_after_id: string | null;
  outcome: "resolved" | "still_inconsistent" | "awaiting_correction" | null;
  created_at: string;
}

export interface GroupDetail extends ConsistencyGroup {
  current: boolean;
  conversations: {
    conversation_id: string;
    title: string;
    messages: { message_id: string; speaker: "customer" | "assistant"; text: string; cited: boolean }[];
    tool_steps: ToolStepEvidence[];
    consent_decisions: { event_id: string; decision: string | null; recorded_status: string; error_code: string | null }[];
    policy_checks: { event_id: string; tool: string | null; status: string; error_code: string | null }[];
    material_facts: Record<string, unknown>;
  }[];
  comparisons: Comparison[];
  not_grouped: (Comparison & { metric: MetricComparison })[];
  resolutions: Resolution[];
  result_history: { result_id: string; run_id: string; status: ConsistencyStatus; consistency_score: number | null;
    config_version: number; created_at: string }[];
  revisions: Record<string, { revision: number; status: string; action: string; actor_name: string; note: string | null;
    created_at: string; payload: { ratings: Record<string, { result: string | null }> } }[]>;
  rubric_criteria: { metric: string; description: string };
}

export interface ConsistencyConfig {
  instructions: string;
  metrics: string[];
  exact_enabled: boolean;
  semantic_enabled: boolean;
  similarity_threshold: number;
  consistency_threshold: number;
  min_reviewers: number;
  score_tolerance: number;
  severity_comparison: "off" | "any_difference" | "two_levels";
  max_candidates: number;
}

export interface ConfigView {
  version: number;
  config: ConsistencyConfig;
  defaults: ConsistencyConfig;
  help: Record<keyof ConsistencyConfig, string>;
  saved_by: string;
  saved_at: string;
}

export interface RunResult {
  run_id: string; trigger: string; config_version: number; model_calls: number; groups: number;
  counts: Record<string, number>; created_at: string;
}

export const getConsistency = () => request<ConsistencyOverview>("/api/consistency", "GET");
export const getGroup = (id: string) => request<GroupDetail>(`/api/consistency/groups/${encodeURIComponent(id)}`, "GET");
export const getConsistencyConfig = () => request<ConfigView>("/api/consistency/config", "GET");
export const saveConsistencyConfig = (config: ConsistencyConfig, savedBy: ReviewerId) =>
  request<ConfigView>("/api/consistency/config", "PUT", { ...config, saved_by: savedBy });
export const runConsistency = () => request<RunResult>("/api/consistency/run", "POST");
export const seedConsistencyDemo = () => request<{ created: string[]; run: RunResult }>("/api/consistency/seed", "POST");

export interface ResolveRequest {
  action: "reconcile" | "request_correction";
  reason: string;
  resolved_by: ReviewerId;
  agreed_result?: "pass" | "fail" | "na";
  reviewer_ids?: string[];
}

export const resolveGroup = (id: string, body: ResolveRequest) =>
  request<{ resolution: Resolution; run: RunResult }>(`/api/consistency/groups/${encodeURIComponent(id)}/resolve`, "POST", body);

export const STATUS_TEXT: Record<ConsistencyStatus, string> = {
  consistent: "Consistent", inconsistent: "Human review required", pending: "Pending: needs another review",
  unavailable: "Unavailable", resolved: "Resolved",
};
export const STATUS_TONE: Record<ConsistencyStatus, "ok" | "warn" | "risk" | "neutral"> = {
  consistent: "ok", inconsistent: "risk", pending: "neutral", unavailable: "warn", resolved: "ok",
};
export const COMPARISON_TEXT: Record<ComparisonType, string> = {
  same_conversation: "Same conversation", similar_conversations: "Similar conversations",
};

export const pct = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "—" : `${value.toFixed(digits)}%`;
