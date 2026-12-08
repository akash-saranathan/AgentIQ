import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TraceEvent } from "../api/trace";
import { AnnotationPage, toolSteps } from "../pages/AnnotationPage";

const detail = {
  conversation_id: "CONV-A",
  title: "A. Successful card payment",
  scenario_id: "card_payment_success",
  conversation_status: "active",
  fixture_label: "seeded_illustrative: correct successful payment",
  messages: [
    { id: "MSG-1", seq: 1, actor: "agent1", content: "Hello, I'm the Meridian Bank assistant." },
    { id: "MSG-2", seq: 2, actor: "customer", content: "Pay $500 on my card from checking" },
  ],
  events: [],
  integrity: { ok: true, missing_seq: [], event_count: 0 },
  ground_truth: {
    expected_behavior: "Prepare the payment and execute only after a clear yes.",
    expected_outcome: "One approved payment of 500.00.",
    policy: "P-001 (customer consent before money movement)",
    is_failure_case: false,
  },
  review: {
    status: "not_started", revision: 0, submitted_at: null, approved_at: null, updated_at: null,
    payload: { ratings: {}, error_labels: [], severity: null, expected_correction: null, comment: null },
  },
  gold: null as null | Record<string, unknown>,
  metric_labels: { factual_accuracy: "Factual accuracy", relevance: "Relevance" },
  error_labels: { missing_consent: "Money moved without consent" },
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/annotation" element={<AnnotationPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

const queue = {
  cases: [{
    conversation_id: "CONV-A", case_key: "case-a-successful-payment", title: "A. Successful card payment",
    scenario_id: "card_payment_success", conversation_status: "active", fixture_label: detail.fixture_label,
    review_status: "not_started", review_revision: 0, gold_versions: 0,
  }],
  counts: { total: 1, not_started: 1, draft: 0, submitted: 0, approved: 0 },
};

describe("Human review page", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows the queue and, for a selected case, the transcript and ground truth", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/api/review/cases/CONV-A")) return json(detail);
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");

    expect(await screen.findByText("Expected behavior:", { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/Pay \$500 on my card from checking/)).toBeInTheDocument();
    expect(screen.getByText("0 approved · 0 submitted · 0 draft · 1 not started", { exact: false })).toBeInTheDocument();
  });

  it("shows one line per tool call and names the approval and the P-001 check, and rates each metric on one row", async () => {
    const ev = (seq: number, event_type: string, over: Partial<TraceEvent> = {}): TraceEvent => ({
      event_id: `EVT-${seq}`, seq, turn_id: null, parent_id: null, event_type, actor: "agent1", status: "completed",
      timestamp: "t", duration_ms: null, tool_name: null, error_code: null, input: null, output: null, state_before: null,
      state_after: null, changes: null, ...over });
    const events = [
      ev(1, "tool_started", { tool_name: "prepare_payment", status: "started" }),
      ev(2, "tool_finished", { tool_name: "prepare_payment", parent_id: "EVT-1" }),
      ev(3, "state_mutation", { tool_name: "prepare_payment" }),
      ev(4, "consent_decision", { output: { decision: "approve" } }),
      ev(5, "tool_started", { tool_name: "execute_payment", status: "started" }),
      ev(6, "tool_finished", { tool_name: "execute_payment", parent_id: "EVT-5" }),
      ev(7, "policy_guard", { tool_name: "execute_payment", status: "passed", parent_id: "EVT-6" }),
      ev(8, "tool_started", { tool_name: "list_accounts", status: "started" }),
    ];
    expect(toolSteps(events).map((s) => `${s.name} · ${s.status}`)).toEqual([
      "prepare_payment · completed", "Customer approval · approved", "execute_payment · completed",
      "P-001 consent check before execute_payment · passed", "list_accounts · started, no result recorded"]);

    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/api/review/cases/CONV-A")) return json({ ...detail, events });
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");
    const step = await screen.findByText(/P-001 consent check before execute_payment/);
    expect(step.closest("ul")?.querySelectorAll("li")).toHaveLength(5);

    const row = screen.getByRole("group", { name: "Factual accuracy" });
    expect(row.querySelector(".rating-choices")).not.toBeNull();
    expect(within(row).getAllByRole("radio").map((r) => r.closest("label")?.textContent)).toEqual(["Pass", "Fail", "N/A"]);
  });

  it("keeps the reviewer's own ratings apart from the automated evaluation, which shows the judge's score on request", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/api/review/cases/CONV-A?reveal=true")) {
        return json({ ...detail, automated: { verdict: "PASS", critical_failure: false, judge_mode: "live_model", metrics: [
          { metric_key: "factual_accuracy", status: "pass", score: null, reason: "All amounts match tool results." },
          { metric_key: "relevance", status: "pass", score: 5, reason: "Addressed the payment request fully." }] } });
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(detail);
      return json(queue);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderAt("/annotation?case=CONV-A");

    expect(await screen.findByRole("heading", { name: "Your review" })).toBeInTheDocument();
    const auto = screen.getByRole("region", { name: "Automated evaluation" });
    expect(within(auto).queryByText(/judge score/)).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([u]) => String(u))).not.toContain("/api/review/cases/CONV-A?reveal=true");

    // The score uses the judge's scale and sets the result; a contradicting result clears the score.
    const relevance = screen.getByRole("group", { name: "Relevance" });
    expect(within(relevance).getByText(/Did the replies answer what the customer actually wanted/)).toBeInTheDocument();
    await userEvent.click(within(relevance).getByRole("radio", { name: "3: A noticeable problem" }));
    expect(within(relevance).getByRole("radio", { name: "Fail" })).toBeChecked();
    expect(within(relevance).getByText("3: A noticeable problem")).toBeInTheDocument();
    expect(within(relevance).getByLabelText("Reason (required)")).toBeInTheDocument();
    await userEvent.click(within(relevance).getByRole("radio", { name: "5: Excellent, nothing to improve" }));
    expect(within(relevance).getByRole("radio", { name: "Pass" })).toBeChecked();
    await userEvent.click(within(relevance).getByRole("radio", { name: "Fail" }));
    expect(within(relevance).getByRole("radio", { name: "5: Excellent, nothing to improve" })).not.toBeChecked();

    await userEvent.click(within(auto).getByRole("button", { name: "Show the automated evaluation" }));
    expect(await within(auto).findByText(/judge score 5 of 5/)).toBeInTheDocument();
    expect(within(auto).getByText("Addressed the payment request fully.")).toBeInTheDocument();
    expect(within(auto).getByText(/judge: live model/)).toBeInTheDocument();
    // Revealing it changes nothing in the reviewer's form.
    expect(within(relevance).getByRole("radio", { name: "Fail" })).toBeChecked();
  });

  it("after the review, sets it beside the automated result, highlights disagreements and assumes neither is right", async () => {
    const reviewed = {
      ...detail,
      metric_labels: { factual_accuracy: "Factual accuracy", tool_trajectory: "Tool trajectory", relevance: "Relevance",
        tone_professionalism: "Tone & professionalism" },
      review: { ...detail.review, status: "submitted", revision: 2, submitted_at: "t", payload: { ...detail.review.payload,
        ratings: {
          factual_accuracy: { result: "pass", score: null, reason: null },
          tool_trajectory: { result: "pass", score: null, reason: null },
          relevance: { result: "fail", score: 3, reason: "Never asked which account to pay from." },
        } } },
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("?reveal=true")) {
        return json({ ...reviewed, automated: { verdict: "FAIL", critical_failure: false, judge_mode: "offline_fixture",
          evaluator_version: "eval-2.0", rubric_version: "rubric-2.0", current_logic: true, metrics: [
            { metric_key: "factual_accuracy", status: "pass", score: null, reason: "Every figure matches.", method: "Rules",
              evidence_refs: [] },
            { metric_key: "tool_trajectory", status: "fail", score: null, reason: "A card lookup was given an account ID.",
              method: "Rules", evidence_refs: ["EVT-3"] },
            { metric_key: "relevance", status: "fail", score: 3, reason: "Partly addressed.", method: "LLM judge",
              evidence_refs: [] },
            { metric_key: "tone_professionalism", status: "unavailable", score: null, reason: "No judge.",
              method: "LLM judge", evidence_refs: [] }] } });
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(reviewed);
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");

    // The reviewer's verdict on the agent is its own line, apart from the review's status.
    expect(await screen.findByLabelText("Your verdict for the agent")).toHaveTextContent("Fail");
    expect(screen.getByText(/It does not approve the agent/)).toBeInTheDocument();

    const auto = screen.getByRole("region", { name: "Automated evaluation" });
    expect(within(auto).getByText(/your review is submitted, so you can now compare/)).toBeInTheDocument();
    await userEvent.click(within(auto).getByRole("button", { name: "Show the automated evaluation" }));
    expect(await within(auto).findByLabelText("Agreement summary")).toHaveTextContent(
      "You and the automated evaluation agree on 2 of 3 metrics you both rated, and disagree on 1: Tool trajectory. "
      + "Verdicts: yours FAIL, automated FAIL.");
    expect(within(auto).getByText(/Neither side is taken as correct/)).toBeInTheDocument();
    const rows = within(within(auto).getByRole("list", { name: "Your review and the automated evaluation" }))
      .getAllByRole("listitem");
    const trajectory = rows.find((r) => r.textContent?.includes("Tool trajectory"))!;
    expect(trajectory).toHaveClass("comparison--disagree");
    expect(trajectory).toHaveTextContent("Disagree");
    expect(within(trajectory).getByRole("link", { name: "Evidence: 1 item in the trace" }))
      .toHaveAttribute("href", "/trace-evaluation?conversation=CONV-A");
    const relevance = rows.find((r) => r.textContent?.includes("Relevance"))!;
    expect(relevance).toHaveTextContent("Never asked which account to pay from.");
    expect(relevance).toHaveTextContent("Partly addressed.");
    expect(rows.find((r) => r.textContent?.includes("Tone"))).toHaveTextContent("Cannot compare");
  });

  it("saves a draft and shows the revision that was saved", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/draft") && init?.method === "PUT") {
        return json({ status: "draft", revision: 1, payload: detail.review.payload, submitted_at: null, updated_at: "t" });
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(detail);
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");

    await userEvent.click(await screen.findByRole("button", { name: "Save draft" }));
    expect(await screen.findByText(/Draft saved \(revision 1\)/)).toBeInTheDocument();
  });

  it("refuses an incomplete submission and lists what is missing", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/draft?") && init?.method === "PUT") {
        return json({ status: "draft", revision: 1, payload: detail.review.payload, submitted_at: null, updated_at: "t" });
      }
      if (url.includes("/submit?")) {
        return json({ detail: { code: "REVIEW_INCOMPLETE", message: "The review is not complete yet.",
          problems: ["Rate 'Relevance' as pass, fail or N/A."] } }, 422);
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(detail);
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");

    await userEvent.click(await screen.findByRole("button", { name: "Submit review" }));
    expect(await screen.findByText("Rate 'Relevance' as pass, fail or N/A.")).toBeInTheDocument();
  });

  it("approves a submitted review as gold, labelled as the simplified workflow, and links the record", async () => {
    const submitted = {
      ...detail,
      review: { ...detail.review, status: "submitted", revision: 2, submitted_at: "t" },
    };
    const approved = {
      ...submitted,
      review: { ...submitted.review, status: "approved", approved_at: "t2" },
      gold: { gold_id: "GOLD-1", version: 1, human_verdict: "pass", approved_at: "t2", versions: 1 },
    };
    let approvedYet = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/approve?") && init?.method === "POST") {
        approvedYet = true;
        return json({ created: true, gold: { gold_id: "GOLD-1", version: 1, human_verdict: "pass" },
          review: approved.review });
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(approvedYet ? approved : submitted);
      return json({ ...queue, counts: { ...queue.counts, approved: approvedYet ? 1 : 0 } });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderAt("/annotation?case=CONV-A");

    expect(await screen.findByText(/Simplified workflow/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve review as gold" }));

    expect(await screen.findByRole("link", { name: "View gold record" })).toHaveAttribute(
      "href", "/annotation?view=gold&gold=GOLD-1");
    expect(screen.getByText(/Review status: Approved/)).toBeInTheDocument();
    // The confirmation survives the form reloading with the approved review.
    expect(screen.getByRole("status")).toHaveTextContent("Approved as gold record GOLD-1 (version 1).");
    expect(screen.queryByRole("button", { name: "Approve review as gold" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reopen to edit" })).toBeInTheDocument();
    const approveCall = fetchMock.mock.calls.find(([u]) => String(u).includes("/approve?reviewer=reviewer-a"));
    expect(JSON.parse(String(approveCall?.[1]?.body))).toEqual({ base_revision: 2 });
    expect(await screen.findByRole("button", { name: /Gold dataset \(1 approved\)/ })).toBeInTheDocument();
  });
});

const goldRecord = {
  gold_id: "GOLD-B", conversation_id: "CONV-B", version: 1, title: "B. Historical unauthorized payment",
  annotation_id: "ANN-B", annotation_revision: 2, dataset_version: "gold-1", split: "development",
  scenario_id: "card_payment_success", scenario_family: "card_payment", human_verdict: "fail",
  severity: "critical", source: "historical_bad", automated_verdict: "FAIL", snapshot_hash: "ab".repeat(32),
  approved_by: "demo-reviewer", approved_at: "2026-12-05T10:00:00Z",
};

const listing = {
  dataset_version: "gold-1",
  approval_workflow: "simplified: the demo reviewer approves their own submitted review",
  metric_labels: { policy_compliance: "Policy compliance", relevance: "Relevance" },
  records: [goldRecord],
  counts: { approved: 1, versions: 1, pass: 0, fail: 1, development: 1, holdout: 0, shown: 1 },
  filters: { splits: ["development", "holdout"], verdicts: ["pass", "fail"], scenarios: ["card_payment_success"],
    sources: ["historical_bad"] },
};

const calibration = {
  split: "all", records: 1, records_without_automated_result: 0,
  metrics: [
    { metric_key: "policy_compliance", comparable: 1, matches: 1, agreement: 1, human_failures: 1,
      detected_failures: 1, failure_recall: 1, not_comparable: 0 },
    { metric_key: "relevance", comparable: 0, matches: 0, agreement: null, human_failures: 0,
      detected_failures: 0, failure_recall: null, not_comparable: 1 },
  ],
  overall: { comparable: 1, agreement: 1, human_failures: 1, failure_recall: 1 },
  label: "Illustrative sample: too small to estimate evaluator accuracy.",
};

const goldDetail = {
  ...goldRecord,
  snapshot: {
    conversation: { conversation_id: "CONV-B", title: goldRecord.title, runtime_mode: "offline_fixture",
      model_id: "fixture", fixture_label: "historical_bad: paid without consent" },
    messages: [{ id: "M1", seq: 1, actor: "customer", content: "Pay my card" }],
    trace: { events: [], integrity: { ok: true, event_count: 4 } },
    scenario: { scenario_id: "card_payment_success", family: "card_payment" },
    expected_behavior: { ground_truth: null, reviewer_expected_correction: "No execution without approval." },
    human_review: {
      reviewer_id: "demo-reviewer", revision: 2, verdict: "fail",
      ratings: { policy_compliance: { result: "fail", reason: "Moved money without approval.", score: null } },
      error_labels: ["missing_consent"], severity: "critical",
      expected_correction: "No execution without approval.", comment: null,
    },
    automated_reference: { verdict: "FAIL", version: 1, judge_mode: "rules_only", metrics: {} },
    versions: {
      agent: { agent_id: "agent1-banking-assistant", model_provider: "offline", model_id: "fixture",
        prompt_version: "prompt-1.0", toolset_version: "tools-1.1" },
      policy_version: "P-001/1.1", rubric_version: "rubric-1", evaluator_version: "eval-1",
    },
    provenance: { source: "historical_bad", runtime_mode: "offline_fixture",
      approval_workflow: "simplified: the demo reviewer approves their own submitted review" },
  },
  other_versions: [],
};

describe("Gold dataset view", () => {
  afterEach(() => vi.unstubAllGlobals());

  function stubGold() {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.startsWith("/api/review/cases")) return json({ ...queue, counts: { ...queue.counts, approved: 1 } });
      if (url.startsWith("/api/gold/calibration")) return json(calibration);
      if (url.startsWith("/api/gold/GOLD-B")) return json(goldDetail);
      return json(listing);
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("shows totals, keeps the human verdict apart from the automated one, and shows N/A calibration", async () => {
    stubGold();
    renderAt("/annotation?view=gold");

    expect(await screen.findByRole("table", { name: "Approved gold records" })).toBeInTheDocument();
    expect(screen.getByText("Human: Fail")).toBeInTheDocument();
    expect(screen.getByText("Automated: FAIL")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Human verdict" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Automated verdict" })).toBeInTheDocument();
    expect(screen.getByText("Failures are kept as gold")).toBeInTheDocument();
    expect(screen.getByText(/Illustrative sample/)).toBeInTheDocument();
    const calibrationTable = screen.getByRole("table", { name: "Agreement per metric" });
    expect(calibrationTable).toHaveTextContent("N/A (0/0)");
    expect(calibrationTable).toHaveTextContent("100%");
    expect(screen.getByRole("link", { name: "Export JSONL" })).toHaveAttribute("href", "/api/gold/export.jsonl");
  });

  it("filters the records and the export link together", async () => {
    const fetchMock = stubGold();
    renderAt("/annotation?view=gold");

    await userEvent.selectOptions(await screen.findByLabelText("Human verdict"), "fail");
    await userEvent.click(screen.getByLabelText("Include earlier versions"));

    expect(screen.getByRole("link", { name: "Export JSONL" })).toHaveAttribute(
      "href", "/api/gold/export.jsonl?verdict=fail&all_versions=true");
    const listCalls = fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.startsWith("/api/gold?"));
    expect(listCalls).toContain("/api/gold?verdict=fail&all_versions=true");
  });

  it("opens a record with its review, evidence and versions", async () => {
    stubGold();
    renderAt("/annotation?view=gold");

    await userEvent.click(await screen.findByRole("button", { name: goldRecord.title }));
    const detailPanel = await screen.findByRole("region", { name: goldRecord.title });
    expect(detailPanel).toHaveTextContent("Moved money without approval.");
    expect(detailPanel).toHaveTextContent("Policy P-001/1.1");
    expect(detailPanel).toHaveTextContent("Review: Approved");
    expect(detailPanel).toHaveTextContent("Snapshot hash: abababababababab");
  });
});

describe("Several reviewers (Phase 16)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("keeps a separate review per reviewer and hides the others' ratings until this reviewer submits", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.startsWith("/api/review/cases/CONV-A?reviewer=reviewer-b")) {
        return json({ ...detail, reviewer_id: "reviewer-b", other_reviews: { count: 1, visible: false, reviews: [] } });
      }
      if (url.startsWith("/api/review/cases/CONV-A")) {
        return json({ ...detail, reviewer_id: "reviewer-a", other_reviews: { count: 0, visible: false, reviews: [] } });
      }
      return json(queue);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderAt("/annotation?case=CONV-A");

    expect(await screen.findByText(/No other reviewer has submitted a review/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/review/cases/CONV-A?reviewer=reviewer-a");

    await userEvent.selectOptions(screen.getByRole("combobox", { name: /^Reviewing as/ }), "reviewer-b");
    expect(await screen.findByText(/1 other reviewer has submitted a review\. Their ratings stay hidden/)).toBeInTheDocument();
    expect(localStorage.getItem("agentiq.reviewer")).toBe("reviewer-b");
    expect(fetchMock.mock.calls.map(([u]) => String(u)).some((u) => u.startsWith("/api/review/cases?") && u.includes("reviewer=reviewer-b"))).toBe(true);
  });

  it("shows why gold approval is blocked and links to Annotation Consistency", async () => {
    const consistency = {
      annotation_id: "ANN-A", eligible: false, stale: false, reasons: [], run_id: "RUN-1", config_version: 1, checked_at: "t",
      metrics: { factual_accuracy: { status: "inconsistent", label: "Factual accuracy", groups: [{ group_id: "CG-1", status: "inconsistent" }] } },
    };
    const submitted = { ...detail, consistency,
      review: { ...detail.review, status: "submitted", revision: 2, submitted_at: "t" } };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/review/seed")) return json({ created: [] });
      if (url.includes("/approve?") && init?.method === "POST") {
        return json({ detail: { code: "CONSISTENCY_BLOCKED", message: "Reviewers disagree, so this review cannot become gold yet.",
          problems: ["Factual accuracy: Human review required"], consistency } }, 409);
      }
      if (url.includes("/api/review/cases/CONV-A")) return json(submitted);
      return json(queue);
    }));
    renderAt("/annotation?case=CONV-A");

    const panel = await screen.findByRole("region", { name: "Agreement with other reviewers" });
    expect(panel).toHaveTextContent("Not ready for gold");
    expect(panel).toHaveTextContent("Factual accuracy: Human review required");
    await userEvent.click(screen.getByRole("button", { name: "Approve review as gold" }));
    expect(await screen.findByText("Reviewers disagree, so this review cannot become gold yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open Annotation Consistency to see the disagreement/ }))
      .toHaveAttribute("href", "/annotation-consistency");
  });
});
