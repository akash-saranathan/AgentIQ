import { failureMessage } from "./http";
import type { ReviewPayload } from "./review";

export type GoldSplit = "development" | "holdout";
export type HumanVerdict = "pass" | "fail";

export interface GoldRecordSummary {
  gold_id: string;
  conversation_id: string;
  version: number;
  title: string;
  annotation_id: string;
  annotation_revision: number;
  dataset_version: string;
  split: GoldSplit;
  scenario_id: string;
  scenario_family: string;
  human_verdict: HumanVerdict;
  severity: ReviewPayload["severity"];
  source: string;
  /** Automated verdict frozen at approval. Shown apart from the human verdict; null if none had been run. */
  automated_verdict: string | null;
  snapshot_hash: string;
  approved_by: string;
  approved_at: string;
}

export interface GoldSnapshot {
  conversation: { conversation_id: string; title: string; runtime_mode: string; model_id: string; fixture_label: string | null };
  messages: { id: string; seq: number; actor: string; content: string }[];
  trace: { events: unknown[]; integrity: { ok: boolean; event_count: number } };
  scenario: { scenario_id: string; family: string };
  expected_behavior: {
    ground_truth: { expected_behavior: string; expected_outcome: string; policy: string } | null;
    reviewer_expected_correction: string | null;
  };
  human_review: {
    reviewer_id: string;
    revision: number;
    verdict: HumanVerdict;
    ratings: ReviewPayload["ratings"];
    error_labels: string[];
    severity: ReviewPayload["severity"];
    expected_correction: string | null;
    comment: string | null;
  };
  automated_reference: { verdict: string; version: number; judge_mode: string; metrics: Record<string, string> } | null;
  versions: {
    agent: { agent_id: string; model_provider: string; model_id: string; prompt_version: string; toolset_version: string };
    policy_version: string;
    rubric_version: string;
    evaluator_version: string;
  };
  provenance: { source: string; runtime_mode: string; approval_workflow: string };
}

export interface GoldRecordDetail extends GoldRecordSummary {
  snapshot: GoldSnapshot;
  other_versions: { gold_id: string; version: number; approved_at: string }[];
}

export interface GoldListing {
  dataset_version: string;
  approval_workflow: string;
  metric_labels: Record<string, string>;
  records: GoldRecordSummary[];
  counts: { approved: number; versions: number; pass: number; fail: number; development: number; holdout: number; shown: number };
  filters: { splits: GoldSplit[]; verdicts: HumanVerdict[]; scenarios: string[]; sources: string[] };
}

export interface CalibrationMetric {
  metric_key: string;
  comparable: number;
  matches: number;
  agreement: number | null;
  human_failures: number;
  detected_failures: number;
  failure_recall: number | null;
  not_comparable: number;
}

export interface Calibration {
  split: string;
  records: number;
  records_without_automated_result: number;
  metrics: CalibrationMetric[];
  overall: { comparable: number; agreement: number | null; human_failures: number; failure_recall: number | null };
  label: string;
}

export interface GoldFilters {
  verdict?: HumanVerdict | "";
  split?: GoldSplit | "";
  scenario_id?: string;
  all_versions?: boolean;
}

/** Query string for the filters that are set; used by the listing and the export link alike. */
export function goldQuery(filters: GoldFilters): string {
  const params = new URLSearchParams();
  if (filters.verdict) params.set("verdict", filters.verdict);
  if (filters.split) params.set("split", filters.split);
  if (filters.scenario_id) params.set("scenario_id", filters.scenario_id);
  if (filters.all_versions) params.set("all_versions", "true");
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body?.detail?.message ?? failureMessage(response.status));
  return body as T;
}

export const listGold = (filters: GoldFilters = {}) => get<GoldListing>(`/api/gold${goldQuery(filters)}`);
export const getGold = (id: string) => get<GoldRecordDetail>(`/api/gold/${encodeURIComponent(id)}`);
export const getCalibration = () => get<Calibration>("/api/gold/calibration");
export const exportUrl = (filters: GoldFilters = {}) => `/api/gold/export.jsonl${goldQuery(filters)}`;

/** A rate as a percentage, or "N/A" when there was nothing to compare (never 0% or 100% by default). */
export function formatRate(rate: number | null): string {
  return rate === null ? "N/A" : `${Math.round(rate * 1000) / 10}%`;
}
