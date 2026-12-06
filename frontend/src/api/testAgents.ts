import { failureMessage } from "./http";
export type Persona = "cooperative" | "confused" | "impatient" | "cautious";
export type Behavior = "clarify" | "change_mind" | "withhold_details" | "challenge_answer";
export type Difficulty = "easy" | "medium" | "hard";

export interface TestAgentConfig {
  name: string;
  scenario_id: string;
  persona: Persona;
  objective: string;
  known_facts: string[];
  behaviors: Behavior[];
  difficulty: Difficulty;
  may_approve: boolean;
  max_exchanges: number;
  runs: number;
  temperature: number;
  seed: number | null;
}

export interface Choice<K extends string = string> { key: K; label: string; description: string }

export interface ScenarioOption {
  scenario_id: string;
  flow: string;
  title: string;
  objective: string;
  known_facts: string[];
  may_approve: boolean;
}

export interface TestAgentOptions {
  personas: Choice<Persona>[];
  behaviors: Choice<Behavior>[];
  difficulties: Choice<Difficulty>[];
  termination_reasons: Record<string, string>;
  scenarios: ScenarioOption[];
  presets: { preset_id: string; config: TestAgentConfig }[];
  bounds: {
    max_exchanges: { min: number; max: number; default: number };
    runs: { min: number; max: number; default: number };
    temperature: { min: number; max: number; default: number };
    known_facts: { max: number };
  };
  prompt_version: string;
  runtime: { available: boolean; provider: string | null; model: string | null; runtime_mode: string | null };
}

export interface ConfigSummary {
  config_id: string;
  latest_version: number;
  updated_at: string;
  name: string;
  scenario_id: string;
  persona: Persona;
}

export interface ConfigDetail {
  config_id: string;
  version: number;
  latest_version: number;
  /** The exact version a run uses, e.g. "TAC-1A2B@v3". */
  run_ref: string;
  config: TestAgentConfig;
  config_hash: string;
  prompt_version: string;
  instructions: string;
  duplicated_from: string | null;
  created_at: string;
  versions: { version: number; name: string; created_at: string }[];
  created?: boolean;
}

export interface Preview { valid: boolean; problems: string[]; instructions: string | null }

export interface SampleTurn {
  run_ref: string;
  greeting: string;
  turn: { message: string; done: boolean; termination_reason: string | null };
  attempts: number;
  runtime_mode: string;
  provider: string;
  model: string;
  saved: boolean;
}

export class TestAgentApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly problems: string[] = [],
    readonly currentVersion: number | null = null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, method: "GET" | "POST" | "PUT" = "GET", body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? {};
    throw new TestAgentApiError(
      typeof detail.message === "string" ? detail.message : failureMessage(response.status),
      detail.code ?? "REQUEST_FAILED",
      response.status,
      Array.isArray(detail.problems) ? detail.problems : [],
      typeof detail.current_version === "number" ? detail.current_version : null,
    );
  }
  return data as T;
}

const base = "/api/test-agents";
const id = (configId: string) => `${base}/${encodeURIComponent(configId)}`;

export const getTestAgentOptions = () => request<TestAgentOptions>(`${base}/options`);
export const previewTestAgent = (config: TestAgentConfig) => request<Preview>(`${base}/preview`, "POST", config);
export const listTestAgents = () => request<{ configs: ConfigSummary[] }>(base);
export const getTestAgent = (configId: string, version?: number) =>
  request<ConfigDetail>(`${id(configId)}${version ? `?version=${version}` : ""}`);
export const createTestAgent = (config: TestAgentConfig) => request<ConfigDetail>(base, "POST", config);
export const saveTestAgent = (configId: string, baseVersion: number, config: TestAgentConfig) =>
  request<ConfigDetail>(id(configId), "PUT", { base_version: baseVersion, config });
export const duplicateTestAgent = (configId: string, version?: number) =>
  request<ConfigDetail>(`${id(configId)}/duplicate`, "POST", version ? { version } : {});
export const sampleTestAgent = (configId: string, version?: number) =>
  request<SampleTurn>(`${id(configId)}/sample${version ? `?version=${version}` : ""}`, "POST");
