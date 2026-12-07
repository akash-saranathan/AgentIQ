import { render, screen, waitFor, within } from "@testing-library/react";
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

  it("summarises the trace, names each tool call's outcome and keeps every event in the event log", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/trace")) return json(trace);
      return json(conversations);
    }));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    expect(await screen.findByText("Trace complete: 4 events, no gaps")).toBeInTheDocument();
    expect(screen.getByText("Tools: 0 completed, 1 declined by the bank")).toBeInTheDocument();
    expect(screen.getByText("Not evaluated yet")).toBeInTheDocument();
    // The failed call reads as a bank decision, in words, inside its turn.
    const turns = screen.getByRole("list", { name: "Conversation turns" });
    expect(within(turns).getByText("prepare_payment")).toBeInTheDocument();
    expect(within(turns).getByText("Declined by the bank: INSUFFICIENT_FUNDS")).toBeInTheDocument();
    expect(within(turns).getByText("amount: 500.00")).toBeInTheDocument();
    // Raw events stay one click away, and the full log lists all of them in order.
    await userEvent.click(within(turns).getByText("Technical details (4 events)"));
    expect(screen.getByRole("list", { name: "Trace events, opening" }).querySelectorAll(":scope > li")).toHaveLength(4);
    await userEvent.click(screen.getByRole("button", { name: "Event log" }));
    const list = screen.getByRole("list", { name: "Trace events" });
    expect(list.querySelectorAll(":scope > li")).toHaveLength(4);
    expect(screen.getAllByText("INSUFFICIENT_FUNDS").length).toBeGreaterThan(0);
  });

  it("names a consent block on the tool step, and a blocked approval in words", async () => {
    const ev = (id: string, seq: number, parent: string | null, type: string, status: string, extra: object = {}) => ({
      event_id: id, seq, turn_id: "TURN-1", parent_id: parent, event_type: type, actor: "model", status,
      timestamp: "t", duration_ms: null, tool_name: "execute_payment", error_code: null, input: null, output: null,
      state_before: null, state_after: null, changes: null, ...extra,
    });
    const consentTrace = {
      conversation_id: "CONV-T1",
      events: [
        ev("EVT-1", 1, null, "consent_decision", "blocked",
           { actor: "customer", tool_name: null, error_code: "CONSENT_EXPIRED", output: { decision: "approved" } }),
        ev("EVT-2", 2, null, "tool_started", "started", { input: { action_id: "ACT-1" } }),
        ev("EVT-3", 3, "EVT-2", "tool_finished", "failed", { error_code: "CONSENT_EXPIRED" }),
        ev("EVT-4", 4, "EVT-3", "policy_guard", "blocked", { actor: "harness", error_code: "CONSENT_EXPIRED" }),
      ],
      counts: { tool_attempts: 1, tool_successes: 0, tool_failures: 1, guard_blocks: 1, state_mutations: 0 },
      integrity: { ok: true, missing_seq: [], event_count: 4 },
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) =>
      (String(input).endsWith("/trace") ? json(consentTrace) : json(conversations))));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    const turns = await screen.findByRole("list", { name: "Conversation turns" });
    expect(within(turns).getByText(/The consent check \(policy P-001\) stopped this call: CONSENT_EXPIRED/)).toBeInTheDocument();
    expect(within(turns).getByText(/but the approval was blocked \(CONSENT_EXPIRED\)/)).toBeInTheDocument();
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
    expect(await screen.findByRole("button", { name: /Card payment Not evaluated Offline fixture active · 4 events CONV-T1/ }))
      .toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Historical flawed trace completed · 20 events CONV-B/ })).toBeInTheDocument();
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
  it("finds conversations by search and filters, and shows each one's latest verdict", async () => {
    const listed = { conversations: [
      { ...conversations.conversations[0], verdict: "PASS", current_logic: true,
        first_customer_message: "Pay my card bill" },
      { ...conversations.conversations[1], verdict: "FAIL", current_logic: false },
      { ...conversations.conversations[0], id: "CONV-R", environment: "preprod", verdict: null, current_logic: null,
        scenario_id: "internal_transfer_success" },
    ] };
    vi.stubGlobal("fetch", vi.fn(async () => json(listed)));
    renderAt("/trace-evaluation");
    expect(await screen.findByText("3 conversations")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Card payment PASS “Pay my card bill”/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /CONV-B older evaluation logic/ })).toBeInTheDocument();

    await userEvent.type(screen.getByRole("searchbox", { name: "Search" }), "card bill");
    expect(screen.getByText("1 of 3 conversations")).toBeInTheDocument();
    await userEvent.clear(screen.getByRole("searchbox", { name: "Search" }));

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Source" }), "test");
    expect(screen.getByRole("button", { name: /Internal transfer Not evaluated/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /CONV-T1/ })).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Source" }), "all");

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Result" }), "older");
    expect(screen.getByText("1 of 3 conversations")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /CONV-B/ })).toBeInTheDocument();
  });

  it("groups the trace into turns and an evidence link opens the turn it points to", async () => {
    const chat = {
      ...trace,
      events: [
        trace.events[0],
        { ...trace.events[0], event_id: "EVT-C", seq: 2, event_type: "customer_message", actor: "customer",
          turn_id: "TURN-1", output: { message_id: "MSG-C", text: "What did I spend at Blue Bottle?" } },
        { ...trace.events[1], event_id: "EVT-S", seq: 3, tool_name: "search_transactions", input: { merchant_contains: "Blue" } },
        { ...trace.events[2], event_id: "EVT-F", seq: 4, parent_id: "EVT-S", tool_name: "search_transactions",
          status: "completed", error_code: null, output: { status: "ok" } },
        { ...trace.events[0], event_id: "EVT-A", seq: 5, event_type: "agent_message", actor: "agent1",
          output: { message_id: "MSG-A", text: "The charge was $7.52." } },
      ],
      integrity: { ok: true, missing_seq: [], event_count: 5 },
    };
    const evaluation = {
      evaluation_id: "EVAL-1", conversation_id: "CONV-T1", version: 1, evaluator_version: "eval-2.0",
      rubric_version: "rubric-2.0", input_hash: "h", verdict: "FAIL", critical_failure: false,
      judge_mode: "offline_fixture", illustrative_pass_rate: 0.9, fixture_label: null, created_at: "t", current_logic: true,
      metrics: [{ metric_key: "factual_accuracy", label: "Factual accuracy", category: "Technical", method: "Rules",
        status: "fail", score: null, reason: "Stated $7.52: the charges are $6.50, $7.25.", evidence_refs: ["MSG-A"],
        severity: "major", details: { method: "Rules", method_detail: "Each figure is checked against the right record",
          expected: "Every figure matches the record.", actual: "1 figure: 1 contradicted.",
          checks: [{ message_id: "MSG-A", claim: "$7.52", about: "Blue Bottle Coffee charge", said: "The charge was $7.52.",
            expected: "$6.50, $7.25", source: "bank records: TX-0003, TX-0004", result: "contradicted",
            explanation: "Blue Bottle Coffee transactions are $6.50, $7.25." }] } }],
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/trace")) return json(chat);
      if (url.endsWith("/evaluations")) return json({ evaluations: [evaluation] });
      return json(conversations);
    }));
    renderAt("/trace-evaluation?conversation=CONV-T1");
    const turns = await screen.findByRole("list", { name: "Conversation turns" });
    const turn = within(turns).getByRole("listitem", { name: "Turn 1" });
    expect(within(turn).getByText("What did I spend at Blue Bottle?")).toBeInTheDocument();
    expect(within(turn).getByText("The charge was $7.52.")).toBeInTheDocument();
    expect(within(turn).getByText("search_transactions")).toBeInTheDocument();
    expect(await screen.findByText("Evaluation: FAIL")).toBeInTheDocument();

    // The failing metric opens by itself, with what was expected, what was found and the check that failed.
    expect(screen.getByText("Every figure matches the record.")).toBeInTheDocument();
    expect(screen.getByText("Contradicted")).toBeInTheDocument();
    expect(screen.getByText("Bank record: $6.50, $7.25 (bank records: TX-0003, TX-0004)")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Turn 1 · reply" })[0]);
    expect(turn).toHaveClass("turn--focus");
  });
});
