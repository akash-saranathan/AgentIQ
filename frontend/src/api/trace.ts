import { failureMessage } from "./http";
export interface ConversationListItem {
  id: string;
  scenario_id: string;
  status: string;
  runtime_mode: string;
  environment: string;
  fixture_label: string | null;
  model_id: string;
  created_at: string;
  message_count: number;
  /** Time of the newest message; null only for a conversation with no messages. */
  last_message_at: string | null;
  /** The customer's first message (up to 120 characters); null when the customer never wrote anything. */
  first_customer_message: string | null;
  event_count: number;
  /** The latest evaluation's verdict; null when the conversation was never evaluated. */
  verdict?: "PASS" | "FAIL" | "INCOMPLETE" | null;
  evaluator_version?: string | null;
  rubric_version?: string | null;
  /** False when the latest evaluation used older logic; null when there is none. */
  current_logic?: boolean | null;
}

export interface StateChange {
  path: string;
  before: unknown;
  after: unknown;
}

export interface TraceEvent {
  event_id: string;
  seq: number;
  turn_id: string | null;
  parent_id: string | null;
  event_type: string;
  actor: string;
  status: string;
  timestamp: string;
  duration_ms: number | null;
  tool_name: string | null;
  error_code: string | null;
  input: unknown;
  output: unknown;
  state_before: unknown;
  state_after: unknown;
  changes: StateChange[] | null;
}

export interface TraceView {
  conversation_id: string;
  events: TraceEvent[];
  counts: {
    tool_attempts: number;
    tool_successes: number;
    tool_failures: number;
    guard_blocks: number;
    state_mutations: number;
  };
  integrity: { ok: boolean; missing_seq: number[]; event_count: number };
  /** Where the conversation came from (Phase 12). */
  conversation?: {
    scenario_id: string;
    status: string;
    environment: string;
    runtime_mode: string;
    fixture_label: string | null;
    model_id: string;
    created_at: string;
  };
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.detail?.message ?? failureMessage(response.status));
  }
  return body as T;
}

/** Newest first. source "chat" keeps only Banking Agent chats (the Tab 1 history); no source lists everything. */
export async function listConversations(options: { source?: "chat"; limit?: number } = {}): Promise<ConversationListItem[]> {
  const query = new URLSearchParams();
  if (options.source) query.set("source", options.source);
  if (options.limit) query.set("limit", String(options.limit));
  const suffix = query.toString();
  const body = await getJson<{ conversations: ConversationListItem[] }>(`/api/conversations${suffix ? `?${suffix}` : ""}`);
  return body.conversations;
}

export function fetchTrace(conversationId: string): Promise<TraceView> {
  return getJson<TraceView>(`/api/conversations/${encodeURIComponent(conversationId)}/trace`);
}

/** Friendly label for an event; the raw type stays visible for engineers. */
export function eventLabel(event: TraceEvent): string {
  const names: Record<string, string> = {
    conversation_started: "Conversation started",
    customer_message: "Customer message",
    agent_message: "Assistant reply",
    model_request: "Model request",
    model_response: "Model response",
    tool_started: "Tool attempted",
    tool_finished: "Tool finished",
    policy_guard: "Policy guard",
    consent_decision: "Customer decision",
    state_mutation: "State changed",
    conversation_completed: "Conversation ended",
  };
  const base = names[event.event_type] ?? event.event_type;
  return event.tool_name ? `${base}: ${event.tool_name}` : base;
}
