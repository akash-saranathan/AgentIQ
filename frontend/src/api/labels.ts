// Shared display labels: scenario names and conversation provenance. Every list that shows conversations uses
// these, so a conversation is described the same way on every tab (Phase 12, D-111).
import type { Tone } from "../components/shared";

export const SCENARIO_LABEL: Record<string, string> = {
  txn_inquiry_ambiguous_coffee: "Transaction inquiry",
  dispute_pending_charge: "Transaction dispute",
  card_payment_success: "Card payment",
  card_payment_insufficient_funds: "Card payment, low balance",
  internal_transfer_success: "Internal transfer",
  account_inquiry_balances: "Account inquiry",
};

export const scenarioName = (id: string): string => SCENARIO_LABEL[id] ?? id;

const SOURCE_CLASS_LABEL: Record<string, string> = {
  historical_bad: "Historical flawed trace",
  seeded_illustrative: "Illustrative seeded",
  live_model: "Live model",
  offline_fixture: "Offline script",
};

/** A bare source class, as gold records store it (no environment, so no "chat" or "test run"). */
export const sourceClassName = (cls: string): string => SOURCE_CLASS_LABEL[cls] ?? cls;

export interface ProvenanceInput {
  runtime_mode?: string | null;
  fixture_label?: string | null;
  environment?: string | null;
}

export interface Provenance {
  /** Short tag for lists. */
  text: string;
  tone: Tone;
  /** One sentence for a detail header. */
  detail: string;
}

/** Where a conversation came from: live model, offline replay, illustrative seed or an imported flawed trace. */
export function provenance({ runtime_mode, fixture_label, environment }: ProvenanceInput): Provenance {
  const cls = fixture_label ? fixture_label.split(":")[0].trim() : runtime_mode ?? "";
  const note = fixture_label?.includes(":") ? fixture_label.slice(fixture_label.indexOf(":") + 1).trim() : "";
  if (cls === "historical_bad") {
    return { text: "Historical flawed trace", tone: "warn",
             detail: `Imported historical trace, kept as a known failure${note ? `: ${note}` : ""}. Not a live run.` };
  }
  if (cls === "seeded_illustrative") {
    const where = environment === "simulated_prod" ? "simulated production dataset"
      : environment === "preprod" ? "pre-production dataset" : "review case";
    return { text: "Illustrative seeded", tone: "neutral",
             detail: `Illustrative seeded ${where}, scripted offline${note ? ` (${note})` : ""}. Not a live run.` };
  }
  const testRun = environment === "preprod";
  if (cls === "live_model") {
    return { text: testRun ? "Live test run" : "Live chat", tone: "ok",
             detail: testRun ? "Live test run from Live Testing, answered by the live model."
               : "Live chat from Banking Agent, answered by the live model." };
  }
  if (cls === "offline_fixture") {
    return { text: testRun ? "Offline replay run" : "Offline fixture", tone: "neutral",
             detail: testRun ? "Test run replayed offline from a fixed script, not the live model."
               : "Conversation answered by an offline script, not the live model." };
  }
  return { text: cls || "Unknown source", tone: "neutral", detail: "Source not recorded." };
}
