import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TraceEvaluationPage } from "../pages/TraceEvaluationPage";

const conversations = {
  conversations: [
    { id: "CONV-T1", scenario_id: "card_payment_success", status: "active", runtime_mode: "offline_fixture",
      created_at: "t", message_count: 3, event_count: 4 },
  ],
};

const trace = {
  conversation_id: "CONV-T1",
  events: [
    { event_id: "EVT-1", seq: 1, turn_id: null, parent_id: null, event_type: "conversation_started", actor: "system",
      status: "info", timestamp: "t", duration_ms: null, tool_name: null, error_code: null, input: null,
      output: { scenario_id: "card_payment_success" }, state_before: null, state_after: null, changes: null },
    { event_id: "EVT-2", seq: 2, turn_id: "TURN-1", parent_id: null, event_type: "tool_started", actor: "model",
      status: "started", timestamp: "t", duration_ms: null, tool_name: "prepare_payment", error_code: null,
      input: { amount: "500.00" }, output: null, state_before: null, state_after: null, changes: null },
    { event_id: "EVT-3", seq: 3, turn_id: "TURN-1", parent_id: "EVT-2", event_type: "tool_finished", actor: "model",
      status: "failed", timestamp: "t", duration_ms: 3, tool_name: "prepare_payment", error_code: "INSUFFICIENT_FUNDS",
      input: null, output: { status: "error" }, state_before: null, state_after: null, changes: null },
    { event_id: "EVT-4", seq: 4, turn_id: "TURN-1", parent_id: "EVT-3", event_type: "policy_guard", actor: "harness",
      status: "blocked", timestamp: "t", duration_ms: null, tool_name: "prepare_payment",
      error_code: "INSUFFICIENT_FUNDS", input: null, output: null, state_before: null, state_after: null, changes: null },
  ],
  counts: { tool_attempts: 1, tool_successes: 0, tool_failures: 1, guard_blocks: 1, state_mutations: 0 },
  integrity: { ok: true, missing_seq: [], event_count: 4 },
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/trace-evaluation" element={<TraceEvaluationPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Trace & Evaluation page (Tab 2)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows an honest empty state when no conversation is selected", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(conversations)));
    renderAt("/trace-evaluation");
    expect(await screen.findByText("Select a conversation")).toBeInTheDocument();
    expect(screen.getByText("Not run yet")).toBeInTheDocument();
  });

  it("renders counts, ordered events and failure detail for a selected conversation", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/trace")) return json(trace);
      return json(conversations);
    }));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByText("Trace complete: 4 events, no gaps")).toBeInTheDocument();
    expect(screen.getByText("Tool attempts")).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Trace events" });
    expect(list.querySelectorAll("li")).toHaveLength(4);
    expect(screen.getAllByText("INSUFFICIENT_FUNDS").length).toBeGreaterThan(0);
  });

  it("shows missing events as an integrity problem", async () => {
    const gappy = { ...trace, integrity: { ok: false, missing_seq: [3], event_count: 3 } };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) =>
      String(input).endsWith("/trace") ? json(gappy) : json(conversations)));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByText("Missing events: sequence 3")).toBeInTheDocument();
  });

  it("selecting a conversation from the list loads its trace", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) =>
      String(input).endsWith("/trace") ? json(trace) : json(conversations));
    vi.stubGlobal("fetch", fetchMock);
    renderAt("/trace-evaluation");
    await userEvent.click(await screen.findByRole("button", { name: /CONV-T1/ }));
    await waitFor(() => expect(screen.getByText("Trace complete: 4 events, no gaps")).toBeInTheDocument());
  });
});
