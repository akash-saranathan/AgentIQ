import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunEvent, TestRun } from "../api/testRuns";
import { LiveTestingPage } from "../pages/LiveTestingPage";

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  listeners = new Map<string, ((e: MessageEvent<string>) => void)[]>();
  closed = false;
  constructor(readonly url: string) { FakeEventSource.instances.push(this); }
  addEventListener(type: string, fn: (e: MessageEvent<string>) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), fn]);
  }
  close() { this.closed = true; }
  push(event: RunEvent) {
    for (const fn of this.listeners.get(event.type) ?? []) fn(new MessageEvent(event.type, { data: JSON.stringify(event) }));
  }
}

const ev = (seq: number, type: RunEvent["type"], data: Record<string, unknown>): RunEvent =>
  ({ id: `RUN-1:${seq}`, seq, type, data, created_at: "2026-12-05T10:00:00Z" });

const run = (over: Partial<TestRun> = {}): TestRun => ({
  id: "RUN-1", batch_id: "BATCH-1", position: 1, config_id: "TAC-1", config_version: 2, run_ref: "TAC-1@v2",
  scenario_id: "card_payment_success", run_mode: "offline_fixture", status: "running", stop_reason: null,
  customer_claim: null, error_code: null, stop_requested: false, exchanges: 0, model_calls: 0, conversation_id: "CONV-9",
  evaluation_id: null, verdict: null, created_at: "2026-12-05T10:00:00Z", started_at: "2026-12-05T10:00:00Z",
  finished_at: null, events: [], ...over,
});

const options = (live = false) => ({
  live_available: live, judge_available: live, customer_model: live ? "gemini-3.5-flash-lite" : null,
  agent_model: live ? "gemini-3.5-flash-lite" : null,
  offline_scenarios: ["card_payment_insufficient_funds", "card_payment_success"],
  budget: { live_runs_per_day: 20, live_runs_used_today: 3, live_runs_left_today: 17, max_runs_per_batch: 5,
    max_concurrency: 2, max_model_calls_per_run: 40, run_timeout_s: 480 },
});

const config = {
  config_id: "TAC-1", version: 2, latest_version: 2, run_ref: "TAC-1@v2", config_hash: "h", prompt_version: "p",
  instructions: "x", duplicated_from: null, created_at: "t",
  versions: [{ version: 2, name: "Cautious payer", created_at: "t" }, { version: 1, name: "Cautious payer", created_at: "t" }],
  config: { name: "Cautious payer", scenario_id: "card_payment_success", persona: "cautious", objective: "Pay $500 on my card.",
    known_facts: [], behaviors: [], difficulty: "medium", may_approve: true, max_exchanges: 8, runs: 2,
    temperature: 0.7, seed: null },
};

function batch(runs: TestRun[]) {
  const finished = runs.filter((r) => ["completed", "stopped", "failed"].includes(r.status)).length;
  return { batch_id: "BATCH-1", config_id: "TAC-1", config_version: 2, config_name: "Cautious payer", run_ref: "TAC-1@v2", run_mode: "offline_fixture",
    requested_runs: runs.length, concurrency: 2, created_at: "t", finished,
    counts: { queued: 0, running: runs.length - finished, completed: finished, stopped: 0, failed: 0 },
    verdicts: {}, runs };
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stub(handler: (url: string, init?: RequestInit) => Response | undefined, live = false) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const custom = handler(url, init);
    if (custom) return custom;
    if (url.endsWith("/api/test-runs/options")) return json(options(live));
    if (url.endsWith("/api/test-agents")) return json({ configs: [{ config_id: "TAC-1", latest_version: 2, updated_at: "t",
      name: "Cautious payer", scenario_id: "card_payment_success", persona: "cautious" }] });
    if (url.startsWith("/api/test-agents/TAC-1")) return json(config);
    if (url.startsWith("/api/test-runs/batches?")) return json({ batches: [] });
    if (url.startsWith("/api/test-runs/batches/BATCH-1")) return json(batch([run()]));
    return json({ detail: { code: "NOT_STUBBED", message: url } }, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function ShowUrl() {
  const location = useLocation();
  return <output aria-label="URL">{location.search}</output>;
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes><Route path="/live-testing" element={<><LiveTestingPage /><ShowUrl /></>} /></Routes>
    </MemoryRouter>,
  );
}

describe("Live Testing (Tab 5)", () => {
  beforeEach(() => {
    FakeEventSource.instances = [];
    vi.stubGlobal("EventSource", FakeEventSource);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("opened with nothing selected while a batch is running, it shows that batch and run (BUG-003)", async () => {
    stub((url) => {
      if (url.startsWith("/api/test-runs/batches?")) return json({ batches: [batch([run()])] });
      if (url.startsWith("/api/test-runs/RUN-1")) return json(run({ events: [ev(1, "run_started", { config_name: "Cautious payer" })] }));
      return undefined;
    });
    renderAt("/live-testing");
    expect(await screen.findByText(/Cautious payer · run 1/)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Batch progress" })).toBeInTheDocument();
    const url = new URLSearchParams(screen.getByLabelText("URL").textContent ?? "");
    expect(Object.fromEntries(url)).toEqual({ batch: "BATCH-1", run: "RUN-1", config: "TAC-1", version: "2" });
    // The stream resumes after the stored events, so nothing is shown twice.
    expect(FakeEventSource.instances[0].url).toBe("/api/test-runs/RUN-1/events?after=1");
    // A run in progress is not labelled as a saved one.
    expect(screen.queryByRole("note", { name: "Saved run" })).not.toBeInTheDocument();
  });

  it("says plainly that a run finished before the page opened is a saved replay, and can show it all at once", async () => {
    stub((url) => (url.startsWith("/api/test-runs/RUN-1") ? json(run({
      status: "completed", stop_reason: "customer_done", finished_at: "2026-12-05T10:00:30Z", events: [
        ev(1, "run_started", { config_name: "Cautious payer" }),
        ev(2, "message", { speaker: "agent1", text: "Hello, how can I help?", delivered: true }),
        ev(3, "message", { speaker: "customer", text: "I'd like to pay my card.", delivered: true }),
        ev(4, "run_terminal", { status: "completed", stop_reason: "customer_done" }),
      ] })) : undefined));
    renderAt("/live-testing?run=RUN-1");

    const note = await screen.findByRole("note", { name: "Saved run" });
    expect(note).toHaveTextContent(/Saved run: nothing is running now\./);
    expect(note).toHaveTextContent(/finished on .+; its conversation is replayed from the saved record/);
    expect(FakeEventSource.instances).toHaveLength(0);

    await userEvent.click(within(note).getByRole("button", { name: "Show the whole conversation now" }));
    const log = screen.getByRole("log", { name: "Conversation" });
    expect(within(log).getByText("Hello, how can I help?")).toBeInTheDocument();
    expect(within(log).getByText("I'd like to pay my card.")).toBeInTheDocument();
    expect(within(note).queryByRole("button")).not.toBeInTheDocument();
  });

  it("opened with nothing selected and every batch finished, it shows no run", async () => {
    stub((url) => {
      if (url.startsWith("/api/test-runs/batches?")) {
        return json({ batches: [batch([run({ status: "completed", finished_at: "2026-12-05T10:01:00Z" })])] });
      }
      return undefined;
    });
    renderAt("/live-testing");
    expect(await screen.findByRole("heading", { name: "No run selected" })).toBeInTheDocument();
    expect(screen.getByLabelText("URL")).toHaveTextContent(/^$/);
  });

  it("starts runs with the chosen test customer version and offline mode when no live model is configured", async () => {
    const fetchMock = stub((url, init) => {
      if (url === "/api/test-runs" && init?.method === "POST") return json(batch([run(), run({ id: "RUN-2", position: 2 })]), 202);
      if (url.startsWith("/api/test-runs/RUN-1")) return json(run());
      return undefined;
    });
    renderAt("/live-testing?config=TAC-1&version=1");

    expect(await screen.findByRole("radio", { name: /Live model \(not configured\)/ })).toBeDisabled();
    expect(screen.getByRole("radio", { name: /Offline replay/ })).toBeChecked();
    expect(screen.getByLabelText("Version")).toHaveValue("1");
    expect(screen.getByText(/Live runs left today: 17 of 20/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Start 2 runs" }));

    const post = fetchMock.mock.calls.find(([u, i]) => String(u) === "/api/test-runs" && i?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ config_id: "TAC-1", version: 1, runs: 2, run_mode: "offline_fixture" });
    expect(await screen.findByRole("heading", { name: "Batch progress" })).toBeInTheDocument();
    // The URL keeps the test customer and the version the batch used, so a reload shows the same choice.
    const url = new URLSearchParams(screen.getByLabelText("URL").textContent ?? "");
    expect(Object.fromEntries(url)).toEqual({ config: "TAC-1", version: "2", batch: "BATCH-1", run: "RUN-1" });
  });

  it("shows streamed turns as two agents, tool steps, the claim and links to trace and annotation", async () => {
    stub((url) => {
      if (url.startsWith("/api/test-runs/RUN-1")) return json(run({ events: [ev(1, "run_started", { config_name: "Cautious payer" })] }));
      return undefined;
    });
    renderAt("/live-testing?run=RUN-1&batch=BATCH-1");
    await screen.findByText(/Cautious payer · run 1/);
    const source = FakeEventSource.instances[0];
    expect(source.url).toBe("/api/test-runs/RUN-1/events?after=1");

    act(() => {
      source.push(ev(2, "message", { speaker: "agent1", text: "Hello, how can I help?", delivered: true }));
      source.push(ev(3, "stage", { stage: "customer", label: "Test customer is writing" }));
      source.push(ev(4, "message", { speaker: "customer", text: "Pay $500 on my card.", delivered: true }));
      source.push(ev(4, "message", { speaker: "customer", text: "Pay $500 on my card.", delivered: true })); // duplicate
      source.push(ev(5, "tool_finished", { tool_name: "prepare_payment", status: "completed" }));
    });
    const log = screen.getByRole("log", { name: "Conversation" });
    expect(within(log).getAllByText("Pay $500 on my card.")).toHaveLength(1);
    expect(within(log).getByText("Test customer")).toBeInTheDocument();
    expect(within(log).getByText("Chase Agent")).toBeInTheDocument();
    expect(within(log).getByText("prepare_payment")).toBeInTheDocument();
    // Both agents are numbered, and the progress shows the conversation under way.
    expect(within(log).getByText("Agent 1")).toBeInTheDocument();
    expect(within(log).getByText("Agent 2")).toBeInTheDocument();
    const progress = screen.getByRole("list", { name: "Run progress" });
    expect(within(progress).getByText(/Conversation \(1 turn\)/).closest("li")).toHaveAttribute("aria-current", "step");
    expect(screen.getByText(/Test customer is writing · 1 customer turn/)).toBeInTheDocument();
    expect(screen.getByText(/Offline replay: scripted messages, not a live conversation/)).toBeInTheDocument();

    const finished = run({ status: "completed", stop_reason: "customer_done", customer_claim: "objective_met",
      evaluation_id: "EVAL-1", verdict: "PASS", finished_at: "2026-12-05T10:00:30Z" });
    stub((url) => (url.startsWith("/api/test-runs/RUN-1") ? json(finished) : undefined));
    await act(async () => {
      source.push(ev(6, "evaluation_finished", { evaluation_id: "EVAL-1", verdict: "PASS", judge_mode: "live_model" }));
      source.push(ev(7, "run_terminal", { status: "completed", stop_reason: "customer_done" }));
    });
    expect(source.closed).toBe(true);
    expect(await screen.findByText(/The test customer claimed: objective met/)).toBeInTheDocument();
    expect(screen.getByText("PASS")).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Run progress" })).getAllByText(/\(done\)/)).toHaveLength(3);
    expect(screen.getByRole("link", { name: "Open trace and evaluation" })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-9");
    expect(screen.getByRole("link", { name: "Review in Annotation" })).toHaveAttribute("href", "/annotation?case=CONV-9");
  });

  it("after a refresh shows the stored events and resumes the stream after the last one", async () => {
    stub((url) => (url.startsWith("/api/test-runs/RUN-1") ? json(run({ events: [
      ev(1, "run_started", { config_name: "Cautious payer" }),
      ev(2, "message", { speaker: "agent1", text: "Hello, how can I help?", delivered: true }),
      ev(3, "message", { speaker: "customer", text: "I'd like to pay my card.", delivered: true }),
    ] })) : undefined));
    renderAt("/live-testing?run=RUN-1");

    expect(await screen.findByText("I'd like to pay my card.")).toBeInTheDocument();
    expect(FakeEventSource.instances[0].url).toBe("/api/test-runs/RUN-1/events?after=3");
  });

  it("sends Stop and shows a message written after Stop as not sent", async () => {
    const fetchMock = stub((url, init) => {
      if (url === "/api/test-runs/RUN-1/stop" && init?.method === "POST") return json(run({ stop_requested: true }));
      if (url.startsWith("/api/test-runs/RUN-1")) return json(run());
      return undefined;
    });
    renderAt("/live-testing?run=RUN-1");

    await userEvent.click(await screen.findByRole("button", { name: "Stop" }));
    expect(fetchMock.mock.calls.some(([u, i]) => String(u) === "/api/test-runs/RUN-1/stop" && i?.method === "POST")).toBe(true);
    expect(await screen.findByRole("button", { name: "Stopping…" })).toBeDisabled();
    act(() => {
      FakeEventSource.instances[0].push(ev(2, "message", { speaker: "customer", text: "Okay, go ahead.", delivered: false,
        note: "Written after Stop was pressed; not sent." }));
    });
    expect(screen.getByText(/Not sent: Written after Stop was pressed/)).toBeInTheDocument();
  });

  it("keeps the batch's row under Recent batches in step with the batch progress", async () => {
    const done = run({ status: "completed", verdict: "INCOMPLETE", finished_at: "2026-12-05T10:00:30Z" });
    stub((url) => {
      if (url.startsWith("/api/test-runs/batches?")) return json({ batches: [batch([run()])] }); // loaded while running
      if (url.startsWith("/api/test-runs/batches/BATCH-1")) return json(batch([done]));
      if (url.startsWith("/api/test-runs/RUN-1")) return json(done);
      return undefined;
    });
    renderAt("/live-testing?batch=BATCH-1&run=RUN-1");

    expect(await screen.findByText(/1 of 1/)).toBeInTheDocument(); // the batch panel
    const recent = screen.getByRole("button", { name: /Cautious payer \(v2\) · 1 run/ });
    expect(recent).toHaveTextContent("offline · 1/1 finished");
  });

  it("does not open a stream for a finished run", async () => {
    stub((url) => (url.startsWith("/api/test-runs/RUN-1")
      ? json(run({ status: "stopped", stop_reason: "cancelled", finished_at: "2026-12-05T10:00:05Z",
        events: [ev(1, "run_terminal", { status: "stopped", stop_reason: "cancelled" })] }))
      : undefined));
    renderAt("/live-testing?run=RUN-1");

    expect(await screen.findByText(/Stopped by you/)).toBeInTheDocument();
    expect(screen.getByText(/stopped runs make no further model calls/)).toBeInTheDocument();
    expect(FakeEventSource.instances).toHaveLength(0);
  });
});
