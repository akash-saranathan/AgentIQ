import { failureMessage } from "./http";
export interface ScenarioSummary {
  scenario_id: string;
  flow: string;
  flow_label: string;
  variant: string;
}

export interface ChatMessage {
  seq: number;
  actor: "customer" | "agent1" | "system";
  content: string;
  created_at: string;
}

export interface PendingAction {
  action_id: string;
  action_type: "payment" | "transfer";
  amount: string;
  expires_at: string;
  /** Account the money leaves, e.g. "Everyday Checking (••••1001)". From the database, like the confirmation text. */
  source: string;
  /** Card or account the money goes to. */
  target: string;
}

export interface ConversationView {
  conversation_id: string;
  scenario_id: string;
  status: string;
  runtime_mode: "live_model" | "offline_fixture";
  model: { provider: string; model_id: string };
  created_at: string;
  messages: ChatMessage[];
  pending_action: PendingAction | null;
}

export interface SendResult {
  conversation_id: string;
  reply: { seq: number; actor: string; content: string; created_at: string };
  pending_action: PendingAction | null;
  tool_calls: { tool_name: string; origin: string; status: string; error_code: string | null }[];
}

/** Error with a stable server code (for example PROVIDER_NOT_CONFIGURED). Messages are shown to users. */
export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body?.detail;
    throw new ApiError(detail?.code ?? "HTTP_ERROR", detail?.message ?? failureMessage(response.status),
      response.status);
  }
  return body as T;
}

export async function fetchScenarios(): Promise<ScenarioSummary[]> {
  const body = await request<{ scenarios: ScenarioSummary[] }>("/api/scenarios");
  return body.scenarios;
}

export function createConversation(scenarioId: string): Promise<ConversationView> {
  return request<ConversationView>("/api/conversations", {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId }),
  });
}

export function sendMessage(conversationId: string, content: string): Promise<SendResult> {
  return request<SendResult>(`/api/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
}

/** Ends the conversation: it becomes reviewable in Annotation, and any pending approval expires. */
export function completeConversation(conversationId: string): Promise<ConversationView> {
  return request<ConversationView>(`/api/conversations/${encodeURIComponent(conversationId)}/complete`, { method: "POST" });
}

export function getConversation(conversationId: string): Promise<ConversationView> {
  return request<ConversationView>(`/api/conversations/${encodeURIComponent(conversationId)}`);
}
