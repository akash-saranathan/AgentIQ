import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TraceEvaluationPage } from "../pages/TraceEvaluationPage";

const conversations = {
  conversations: [
    { id: "CONV-T1", scenario_id: "card_payment_success", status: "active", runtime_mode: "offline_fixture",
      environment: "manual_demo", fixture_label: null, model_id: "offline", created_at: "t", message_count: 3,
      event_count: 4 },
    { id: "CONV-B", scenario_id: "card_payment_success", status: "completed", runtime_mode: "offline_fixture",
      environment: "manual_demo", fixture_label: "historical_bad: imported flawed trace (unauthorized payment)",
      model_id: "offline", created_at: "t", message_count: 8, event_count: 20 },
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

  it("names each conversation by scenario and tags where it came from", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/trace")
      ? json({ ...trace, conversation: { scenario_id: "card_payment_success", status: "active",
          environment: "manual_demo", runtime_mode: "live_model", fixture_label: null, model_id: "model-x",
          created_at: "t" } })
      : json(conversations)));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByRole("button", { name: /Card payment CONV-T1 Offline fixture · active · 4 events/ }))
      .toBeInTheDocument();
    expect(screen.getByRole("button", { name: /CONV-B Historical flawed trace/ })).toBeInTheDocument();
    expect(await screen.findByText(/Live chat from Banking Agent, answered by the live model\. Model: model-x\./))
      .toBeInTheDocument();
    expect(screen.getByTestId("source-label")).toHaveTextContent(/each tagged/);
    // An active Banking Agent chat can be picked up again where it was left (BUG-002).
    expect(screen.getByRole("link", { name: "Resume in Banking Agent" }))
      .toHaveAttribute("href", "/banking-agent?conversation=CONV-T1");
  });

  it("a test run or imported trace offers no resume link; an ended chat opens read-only in Banking Agent", async () => {
    const view = (status: string, environment: string) => json({ ...trace, conversation: { scenario_id: "card_payment_success",
      status, environment, runtime_mode: "live_model", fixture_label: null, model_id: "m", created_at: "t" } });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/trace")
      ? view("active", "preprod") : json(conversations)));
    const first = renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByText(/Still active: end it in Banking Agent/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /in Banking Agent/ })).not.toBeInTheDocument();
    first.unmount();

    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/trace")
      ? view("completed", "manual_demo") : json(conversations)));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByRole("link", { name: "Open in Banking Agent" }))
      .toHaveAttribute("href", "/banking-agent?conversation=CONV-T1");
    expect(screen.getByRole("link", { name: "Review in Annotation" })).toBeInTheDocument();
  });

  it("an unknown conversation shows an error and offers nothing to evaluate", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/trace")
      ? json({ detail: { code: "CONVERSATION_NOT_FOUND", message: "No conversation with that ID." } }, 404)
      : json(conversations)));
    renderAt("/trace-evaluation?conversation=CONV-NOPE");
    expect(await screen.findByText("Trace unavailable")).toBeInTheDocument();
    expect(screen.getByText("Nothing to evaluate")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Run evaluation|Evaluate/ })).not.toBeInTheDocument();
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
