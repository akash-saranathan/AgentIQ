import { failureMessage } from "./http";
export type Band = "healthy" | "soft" | "hard" | "no_data";
export type ReadinessStatus = "ready" | "needs_review" | "insufficient_evidence" | "not_ready";

export interface MetricSummary {
  metric_key: string;
  label: string;
  category: string;
  method: string;
  definition: string;
  pass: number;
  fail: number;
  na: number;
  unavailable: number;
  error: number;
  denominator: number;
  /** pass / (pass + fail); null when nothing was scored (shown as N/A, never 0% or 100%). */
  rate: number | null;
  band: Band;
  threshold: { healthy_min: number; soft_min: number };
}

export interface VersionSummary {
  agent_version: string | null;
  conversations: number;
  evaluated: number;
  not_evaluated: number;
  complete: number;
  incomplete: number;
  passed: number;
  failed: number;
  pass_rate: number | null;
  critical_failures: number;
  evaluated_by_cohort: Record<string, number>;
  sources: Record<string, number>;
  rubric_versions: string[];
  judge_modes: Record<string, number>;
  metrics: MetricSummary[];
}

export interface FailureItem {
  conversation_id: string;
  case_key: string | null;
  source: string;
  scenario_id: string;
  cohort: string;
  agent_version: string;
  run_date: string;
  evaluation_id: string;
  metric_key: string;
  severity: string;
  reason: string;
  evidence_refs: string[];
}

/** How many conversations in the dashboards were scored with the current evaluation logic, and how many not. */
export interface EvaluationVersions {
  current: { evaluator_version: string; rubric_version: string };
  older_seeded: number;
  older_executed: number;
  older_versions: string[];
}

export interface PreprodDashboard {
  evaluation_versions?: EvaluationVersions;
  filters: {
    candidate_version: string | null;
    baseline_version: string | null;
    source: string;
    scenario_id: string | null;
    cohort: string | null;
    date_from: string | null;
    date_to: string | null;
    rubric_version: string | null;
  };
  options: {
    agent_versions: string[];
    scenarios: string[];
    cohorts: string[];
    sources: string[];
    rubric_versions: string[];
    date_min: string | null;
    date_max: string | null;
  };
  source_label: { kind: "seeded" | "executed" | "mixed"; text: string };
  thresholds: { version: string; metrics: Record<string, { healthy_min: number; soft_min: number }> };
  candidate: VersionSummary;
  baseline: VersionSummary | null;
  comparison: {
    baseline_version: string | null;
    candidate_version: string | null;
    pass_rate_delta_pp: number | null;
    metrics: { metric_key: string; label: string; candidate_rate: number | null; baseline_rate: number | null;
      candidate_denominator: number; baseline_denominator: number; delta_pp: number | null }[];
    notes: string[];
  } | null;
  readiness: {
    status: ReadinessStatus;
    reasons: { level: "critical" | "hard" | "insufficient" | "soft" | "ok" | "info"; text: string }[];
    threshold_version: string;
    min_cohort_sample: number;
    note: string;
  };
  by_scenario: { scenario_id: string; flow: string; conversations: number; evaluated: number; passed: number;
    failed: number; incomplete: number; critical_failures: number; pass_rate: number | null }[];
  top_failures: { metric_key: string; label: string; count: number; critical: number; share: number | null;
    examples: FailureItem[] }[];
  failure_count: number;
}

export class AnalyticsError extends Error {
  constructor(message: string, readonly code: string) {
    super(message);
  }
}

async function request<T>(path: string, method: "GET" | "POST" = "GET"): Promise<T> {
  const response = await fetch(path, { method, headers: { Accept: "application/json" } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? {};
    throw new AnalyticsError(typeof detail.message === "string" ? detail.message : failureMessage(response.status),
      detail.code ?? "REQUEST_FAILED");
  }
  return data as T;
}

/** The dashboard's filters, as URL query parameters (only the ones that are set). */
export type PreprodQuery = Partial<Record<"candidate" | "baseline" | "source" | "scenario" | "cohort" | "date_from"
  | "date_to" | "rubric_version", string>>;

const query = (q: Partial<Record<string, string>>) => {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(q)) if (value !== undefined) params.set(key, value);
  const text = params.toString();
  return text ? `?${text}` : "";
};

export const seedPreprod = () => request<{ built: number; seeded_conversations: number }>(
  "/api/analytics/preprod/seed", "POST");
export const getPreprod = (q: PreprodQuery) => request<PreprodDashboard>(`/api/analytics/preprod${query(q)}`);
export const getPreprodFailures = (q: PreprodQuery & { metric?: string; critical?: string }) =>
  request<{ count: number; failures: FailureItem[] }>(`/api/analytics/preprod/failures${query(q)}`);

export const READINESS_TEXT: Record<ReadinessStatus, string> = {
  ready: "Ready",
  needs_review: "Needs review",
  insufficient_evidence: "Insufficient evidence",
  not_ready: "Not ready",
};

export const pct = (value: number | null) => (value === null ? "N/A" : `${(value * 100).toFixed(1)}%`);
export const pp = (value: number | null) =>
  value === null ? "N/A" : `${value > 0 ? "+" : value < 0 ? "−" : "±"}${Math.abs(value).toFixed(1)} pp`;

// ---- Tab 7: simulated production monitoring ----------------------------------------------------------------------

export type Severity = "critical" | "serious" | "warning" | "info";

export interface ProdMetric {
  metric_key: string;
  label: string;
  pass: number;
  fail: number;
  na: number;
  unavailable: number;
  error: number;
  denominator: number;
  rate: number | null;
  band: Band;
  low_sample: boolean;
}

export interface ProdWindow {
  from: string;
  to: string;
  days: number;
  conversations: number;
  per_day: number;
  evaluated: number;
  passed: number;
  failed: number;
  incomplete: number;
  pass_rate: number | null;
  critical_failures: number;
  cohort_share: Record<string, number | null>;
  scenario_share: Record<string, number | null>;
  agent_versions: string[];
  rubric_versions: string[];
  evaluator_versions: string[];
  metrics: ProdMetric[];
}

export interface SeriesPoint {
  date: string;
  conversations: number;
  pass: number;
  fail: number;
  not_scored: number;
  unavailable: number;
  incomplete: number;
  critical: number;
  rolling: { pass: number; denominator: number; rate: number | null; days: number; band: Band; low_sample: boolean;
    partial: boolean };
}

export interface Segment {
  group: "cohort" | "scenario";
  key: string;
  label: string;
  baseline: { pass: number; fail: number; denominator: number; rate: number | null; band: Band };
  current: { pass: number; fail: number; denominator: number; rate: number | null; band: Band };
  delta_pp: number | null;
  low_sample: boolean;
}

export interface Alert {
  id: string;
  severity: Severity;
  kind: "critical_incident" | "threshold" | "coverage" | "low_sample";
  metric_key: string | null;
  title: string;
  summary: string;
  since: string | null;
  when?: string | null;
  affected: string | null;
  actions: string[];
  conversation_id?: string;
  case_key?: string | null;
  drill: { metric: string; critical: boolean } | null;
}

/** A finding computed by fixed rules from the dashboard's own numbers. */
export interface Insight {
  kind: "observed" | "concentration" | "mix" | "within" | "caution";
  metric_key?: string;
  text: string;
}

export interface ProductionDashboard {
  evaluation_versions?: EvaluationVersions;
  /** open: critical incidents and threshold breaches that need action; informational: coverage and sample notes. */
  alert_counts?: { open: number; critical: number; informational: number; total: number };
  insights?: Insight[];
  /** window: "7" | "14" | "21" | "all" | "custom"; window_days is the length of the current window as shown. */
  filters: { window: string; window_days: number | null; date_from: string | null; date_to: string | null;
    agent_version: string | null; scenario_id: string | null; cohort: string | null; source: string; metric: string };
  options: { agent_versions: string[]; scenarios: string[]; cohorts: string[]; sources: string[];
    windows: { value: string; label: string }[]; metrics: { metric_key: string; label: string }[] };
  source_label: { kind: "seeded" | "executed" | "mixed"; text: string };
  data_range: { from: string | null; to: string | null };
  baseline: ProdWindow | null;
  current: ProdWindow | null;
  comparability: { comparable: boolean; notes: { level: "ok" | "warn" | "info"; text: string }[] };
  thresholds: { version: string; min_sample: number; rolling_days: number };
  metric: { metric_key: string; label: string; definition: string; threshold: { healthy_min: number; soft_min: number };
    baseline: ProdMetric | null; current: ProdMetric | null; delta_pp: number | null; mix_adjusted_rate: number | null };
  pass_rate_delta_pp: number | null;
  series: SeriesPoint[];
  breakdown: Segment[];
  alerts: Alert[];
  note: string;
}

export type ProductionQuery = Partial<Record<"window" | "date_from" | "date_to" | "metric" | "version" | "scenario" | "cohort" |
  "source", string>>;

export const seedProduction = () => request<{ built: number; seeded_conversations: number }>(
  "/api/analytics/production/seed", "POST");
export const getProduction = (q: ProductionQuery) =>
  request<ProductionDashboard>(`/api/analytics/production${query(q)}`);
export const getProductionFailures = (q: ProductionQuery & { critical?: string; period?: string }) =>
  request<{ count: number; failures: FailureItem[]; period: { name: string; from: string; to: string; days: number } | null }>(
    `/api/analytics/production/failures${query(q)}`);

/** Re-evaluates the illustrative seeded data with the current logic: offline, no model calls, earlier results kept. */
export const reevaluateSeeded = () =>
  request<EvaluationVersions & { reevaluated: number }>("/api/analytics/reevaluate-seeded", "POST");
