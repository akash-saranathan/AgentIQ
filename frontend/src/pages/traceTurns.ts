// Groups a flat trace into exchanges: what the customer said, which tools ran and what the assistant replied
// (Phase 15). The raw events stay attached to each turn, so nothing in the trace is hidden, only folded away.
import type { TraceEvent } from "../api/trace";

export interface ToolStep {
  started: TraceEvent;
  finished: TraceEvent | null;
  /** Guard decisions about this call: a block (with its reason) or a pass. */
  guards: TraceEvent[];
  mutation: TraceEvent | null;
}

export interface Reply {
  text: string;
  messageId: string | null;
  /** Text the harness wrote (a confirmation request), not the model. */
  harness: boolean;
  event: TraceEvent;
}

export interface Turn {
  /** 0 is the opening (before the customer's first message); 1 onwards follow each customer message. */
  index: number;
  customer: { text: string; messageId: string | null; event: TraceEvent } | null;
  replies: Reply[];
  tools: ToolStep[];
  consents: TraceEvent[];
  /** Model failures (timeouts, provider errors) and the conversation's end. */
  notices: TraceEvent[];
  events: TraceEvent[];
}

type Json = Record<string, unknown>;
const obj = (v: unknown): Json => (v && typeof v === "object" ? (v as Json) : {});
const str = (v: unknown): string | null => (typeof v === "string" ? v : null);

export function turnAnchor(index: number): string {
  return `turn-${index}`;
}

export function groupTurns(events: TraceEvent[]): Turn[] {
  const turns: Turn[] = [];
  const fresh = (index: number): Turn => ({
    index, customer: null, replies: [], tools: [], consents: [], notices: [], events: [] });
  let current = fresh(0);
  turns.push(current);
  const byId = new Map<string, ToolStep>();
  for (const e of events) {
    if (e.event_type === "customer_message") {
      current = fresh(turns.length);
      turns.push(current);
      const out = obj(e.output);
      current.customer = { text: str(out.text) ?? "", messageId: str(out.message_id), event: e };
    }
    current.events.push(e);
    switch (e.event_type) {
      case "agent_message": {
        const out = obj(e.output);
        current.replies.push({ text: str(out.text) ?? "", messageId: str(out.message_id),
                               harness: out.origin === "harness_proposal", event: e });
        break;
      }
      case "tool_started": {
        const step: ToolStep = { started: e, finished: null, guards: [], mutation: null };
        current.tools.push(step);
        byId.set(e.event_id, step);
        break;
      }
      case "tool_finished": {
        const step = e.parent_id ? byId.get(e.parent_id) : undefined;
        if (step) {
          step.finished = e;
          byId.set(e.event_id, step);
        }
        break;
      }
      case "policy_guard":
      case "state_mutation": {
        const step = e.parent_id ? byId.get(e.parent_id) : undefined;
        if (step && e.event_type === "policy_guard") step.guards.push(e);
        else if (step) step.mutation = e;
        else current.notices.push(e);
        break;
      }
      case "consent_decision":
        current.consents.push(e);
        break;
      case "model_response":
        if (e.status === "failed") current.notices.push(e);
        break;
      case "conversation_completed":
        current.notices.push(e);
        break;
      default:
        break;
    }
  }
  // An opening with nothing in it but the start event is not worth a card of its own.
  if (turns.length > 1 && turns[0].replies.length === 0 && turns[0].tools.length === 0) {
    turns[1].events.unshift(...turns[0].events);
    turns.shift();
  }
  return turns;
}

/** Message and event ids mapped to the turn that holds them, so an evidence reference can open its turn. */
export function refIndex(turns: Turn[]): Map<string, number> {
  const map = new Map<string, number>();
  for (const t of turns) {
    for (const e of t.events) {
      map.set(e.event_id, t.index);
      const id = str(obj(e.output).message_id);
      if (id) map.set(id, t.index);
    }
  }
  return map;
}

/** One line on how a tool call ended, in plain words. */
export function toolOutcome(step: ToolStep): { text: string; tone: "ok" | "warn" | "risk" | "neutral" } {
  const f = step.finished;
  if (!f) return { text: "No result recorded", tone: "warn" };
  if (f.status === "completed") return { text: "Completed", tone: "ok" };
  const error = obj(obj(f.output).error);
  const message = str(error.message);
  const code = f.error_code ?? str(error.code) ?? "error";
  if (code === "UNKNOWN_TOOL") return { text: "Not available to the model (unknown tool)", tone: "risk" };
  if (code.startsWith("PROVIDER_") || code === "INTERNAL_ERROR") return { text: `Technical failure (${code})`, tone: "warn" };
  return { text: `Declined by the bank: ${message ?? code}`, tone: "neutral" };
}

const DECISION_TEXT: Record<string, string> = {
  approve: "Customer approved",
  reject: "Customer declined",
  unclear: "Reply unclear, so nothing ran",
  superseded: "Replaced by a newer request",
};

export function consentText(e: TraceEvent): string {
  const out = obj(e.output);
  const decision = str(out.decision) ?? "";
  const base = DECISION_TEXT[decision] ?? `Customer decision: ${decision || "recorded"}`;
  if (e.status === "blocked") return `${base}, but the approval was blocked (${e.error_code ?? "expired or invalid"})`;
  return base;
}

export function noticeText(e: TraceEvent): string {
  if (e.event_type === "model_response") return `The model did not answer (${e.error_code ?? "error"})`;
  if (e.event_type === "conversation_completed") {
    const reason = str(obj(e.output).reason);
    return `Conversation ended${reason ? ` (${reason.replace(/_/g, " ")})` : ""}`;
  }
  if (e.event_type === "policy_guard") return `Guard ${e.status}${e.error_code ? `: ${e.error_code}` : ""}`;
  return e.event_type.replace(/_/g, " ");
}

/** Arguments as short "name: value" text. */
export function argsText(input: unknown): string {
  const entries = Object.entries(obj(input));
  if (entries.length === 0) return "no arguments";
  return entries.map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ");
}
