import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConsistencyGroup, GroupDetail, GroupMember } from "../api/consistency";
import { AnnotationConsistencyPage } from "../pages/AnnotationConsistencyPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const member = (over: Partial<GroupMember>): GroupMember => ({
  annotation_id: "ANN-1", reviewer_id: "reviewer-a", reviewer_name: "Avery Chen (fictional)", conversation_id: "CONV-1",
  revision: 2, status: "submitted", rubric_version: "rubric-2.0", result: "pass", score: null,
  reason: "Balance matches the tool result.", severity: null, error_labels: [], comment: null, expected_correction: null,
  submitted_at: "2026-12-08T10:00:00Z", ...over,
});

const conflictGroup: ConsistencyGroup = {
  group_id: "CG-conflict01", group_key: "k1", result_id: "CR-1", metric_key: "factual_accuracy",
  metric_label: "Factual accuracy", comparison_type: "same_conversation", conversation_ids: ["CONV-1"],
  scenario: "Balance inquiry", rubric_version: "rubric-2.0", reviewer_count: 2, reviewers: ["reviewer-a", "reviewer-b"],
  status: "inconsistent", consistency_score: 50, similarity_score: null,
  findings: [{ type: "pass_fail_conflict", blocking: true, text: "Avery assigned Pass, while Blake assigned Fail." }],
  observation: "Avery and Blake reviewed the same conversation. For Factual accuracy, Avery assigned Pass, while Blake assigned Fail. Agreement is 50%. The annotations require human review. The agent does not decide which reviewer is correct.",
  config_version: 1, created_at: "2026-12-08T10:01:00Z", gold_eligible: false,
  members: [
    member({}),
    member({ annotation_id: "ANN-2", reviewer_id: "reviewer-b", reviewer_name: "Blake Morgan (fictional)", result: "fail",
      reason: "The stated balance is wrong.", severity: "major" }),
  ],
};

const unavailableGroup: ConsistencyGroup = {
  ...conflictGroup, group_id: "CG-unavail01", group_key: "k2", metric_key: "policy_compliance",
  metric_label: "Policy compliance", comparison_type: "similar_conversations", conversation_ids: ["CONV-2", "CONV-3"],
  scenario: "Card payment", status: "unavailable", consistency_score: null, similarity_score: null, findings: [],
  observation: "The comparison could not be completed, so no consistency was measured.",
  members: [member({ conversation_id: "CONV-2" }), member({ annotation_id: "ANN-3", reviewer_id: "reviewer-b",
    reviewer_name: "Blake Morgan (fictional)", conversation_id: "CONV-3", result: "fail" })],
};

const consistentGroup: ConsistencyGroup = {
  ...conflictGroup, group_id: "CG-ok01", group_key: "k3", metric_key: "relevance", metric_label: "Relevance",
  status: "consistent", consistency_score: 100, findings: [], gold_eligible: true,
  members: [member({}), member({ annotation_id: "ANN-2", reviewer_id: "reviewer-b", reviewer_name: "Blake Morgan (fictional)" })],
};

const overview = {
  summary: { total: 3, consistent: 1, inconsistent: 1, pending: 0, unavailable: 1, resolved: 0, gold_eligible: 1,
    overall_score: 75, metric_comparisons: 2, metrics_compared: 2 },
  run: { run_id: "RUN-1", trigger: "manual", config_version: 1, model_calls: 0, created_at: "2026-12-08T10:01:00Z" },
  stale: false, config_version: 1, groups: [conflictGroup, unavailableGroup, consistentGroup],
  statuses: ["inconsistent", "unavailable", "pending", "resolved", "consistent"], concepts: {}, model_available: false,
};

const config = {
  instructions: "Compare only like with like.", metrics: ["factual_accuracy", "relevance"], exact_enabled: true,
  semantic_enabled: true, similarity_threshold: 0.8, consistency_threshold: 100, min_reviewers: 2, score_tolerance: 1,
  severity_comparison: "any_difference", max_candidates: 3,
};
const configView = {
  version: 1, config, defaults: config, saved_by: "system", saved_at: "2026-12-08T09:00:00Z",
  help: Object.fromEntries(Object.keys(config).map((k) => [k, `Help for ${k}`])),
};

const detailOf = (g: ConsistencyGroup, over: Partial<GroupDetail> = {}): GroupDetail => ({
  ...g, current: true,
  conversations: g.conversation_ids.map((id) => ({
    conversation_id: id, title: `Conversation ${id}`,
    messages: [{ message_id: `${id}-M1`, speaker: "assistant", text: "Your balance is $1,250.00.", cited: true }],
    tool_steps: [], consent_decisions: [], policy_checks: [], material_facts: {},
  })),
  comparisons: [], not_grouped: [], resolutions: [], result_history: [], revisions: {},
  rubric_criteria: { metric: g.metric_label, description: "Amounts match the tool results" }, ...over,
});

function stub(extra?: (url: string, init?: RequestInit) => Response | null) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const custom = extra?.(url, init);
    if (custom) return custom;
    if (url === "/api/consistency/config") return json(configView);
    if (url.startsWith("/api/consistency/groups/CG-conflict01")) return json(detailOf(conflictGroup));
    if (url.startsWith("/api/consistency/groups/CG-unavail01")) {
      return json(detailOf(unavailableGroup, { comparisons: [{ comparison_id: "CMP-1", conversation_ids: ["CONV-2", "CONV-3"],
        method: "model", status: "unavailable", reason: "No AI model is configured.", metrics: {}, model: null,
        prompt_version: "consistency-prompt-1.0", config_version: 1, created_at: "t" }] }));
    }
    if (url === "/api/consistency") return json(overview);
    return json({});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/annotation-consistency" element={<AnnotationConsistencyPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Annotation Consistency page", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("keeps the three agreement ideas apart and summarises the groups without hiding a conflict", async () => {
    stub();
    renderAt("/annotation-consistency");

    const concepts = await screen.findByRole("region", { name: "Three different checks" });
    expect(concepts).toHaveTextContent("Annotation consistency");
    expect(concepts).toHaveTextContent("Agent consistency");
    expect(concepts).toHaveTextContent("Evaluator calibration");

    const summary = await screen.findByRole("region", { name: "Summary" });
    expect(summary).toHaveTextContent("Overall annotation consistency75.0%");
    expect(summary).toHaveTextContent("1 conflict still open");
    expect(summary).toHaveTextContent("Gold-eligible groups1");
    expect(screen.getByText(/No AI model is configured/)).toBeInTheDocument();
  });

  it("filters the groups by status and keeps the filter in the address", async () => {
    stub();
    renderAt("/annotation-consistency");
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(4);

    await userEvent.click(screen.getByRole("button", { name: "Inconsistent (1)" }));
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
    expect(screen.getByRole("table")).toHaveTextContent("Human review required");
    expect(screen.getByRole("button", { name: "Inconsistent (1)" })).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(screen.getByRole("button", { name: "Pending (0)" }));
    expect(screen.getByText("No groups with this status")).toBeInTheDocument();
  });

  it("shows a conflict side by side and records a person's resolution with a reason", async () => {
    const fetchMock = stub((url, init) => url.endsWith("/resolve") && init?.method === "POST"
      ? json({ resolution: { resolution_id: "RES-1", action: "reconcile", agreed_result: "fail", reviewer_ids: [],
        reason: "x", resolved_by: "reviewer-c", resolved_by_name: "Casey Rivera (fictional)", result_before_id: "CR-1",
        result_after_id: "CR-2", outcome: "resolved", created_at: "t" },
      run: { run_id: "RUN-2", trigger: "resolution", config_version: 1, model_calls: 0, groups: 3, counts: {}, created_at: "t" } })
      : null);
    renderAt("/annotation-consistency?group=CG-conflict01");

    const glance = await screen.findByLabelText("Comparison at a glance");
    expect(glance).toHaveTextContent("Avery Chen: Factual accuracy — Pass");
    expect(glance).toHaveTextContent("Blake Morgan: Factual accuracy — Fail");
    expect(glance).toHaveTextContent("Annotation consistency: 50.0%");
    expect(glance).toHaveTextContent("1 of 2 reviewers chose the most common rating");
    expect(screen.getByText(/The agent does not decide which reviewer is correct/)).toBeInTheDocument();
    // Both reviews show; with a tie neither is the majority, so both are marked as differing.
    expect(screen.getByRole("article", { name: "Avery Chen (fictional)'s review" })).toHaveClass("member-card--disagree");
    expect(screen.getByRole("article", { name: "Blake Morgan (fictional)'s review" })).toHaveTextContent("The stated balance is wrong.");

    await userEvent.selectOptions(screen.getByRole("combobox", { name: /^Acting as/ }), "reviewer-c");
    const record = screen.getByRole("button", { name: "Record resolution and recheck" });
    expect(record).toBeDisabled();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: /^Agreed rating/ }), "fail");
    expect(record).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: /^Resolution reason/ }), "The tool result shows $1,205.00.");
    await userEvent.click(record);

    expect(await screen.findByText(/Resolution RES-1 recorded\. Resolved/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/resolve"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      action: "reconcile", reason: "The tool result shows $1,205.00.", resolved_by: "reviewer-c", agreed_result: "fail" });
    expect(localStorage.getItem("agentiq.reviewer")).toBe("reviewer-c");
  });

  it("shows no similarity or consistency for a comparison that could not be made", async () => {
    stub();
    renderAt("/annotation-consistency?group=CG-unavail01");
    const glance = await screen.findByLabelText("Comparison at a glance");
    expect(glance).toHaveTextContent("Semantic similarity: not available");
    expect(glance).toHaveTextContent("Annotation consistency: — (not measured: the comparison could not be made)");
    expect(screen.getByText(/No AI model is configured\. No similarity or consistency is shown/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Record resolution and recheck" })).not.toBeInTheDocument();
  });

  it("saves the configuration as a new version under the chosen reviewer, with advanced settings folded away", async () => {
    const fetchMock = stub((url, init) => url === "/api/consistency/config" && init?.method === "PUT"
      ? json({ ...configView, version: 2, saved_by: "reviewer-a", config: JSON.parse(String(init.body)) })
      : null);
    renderAt("/annotation-consistency");

    await screen.findByRole("heading", { name: "Consistency Agent configuration" });
    expect(screen.queryByRole("textbox", { name: /Agent instructions/ })).not.toBeInTheDocument();
    expect(screen.getByText("Help for consistency_threshold")).toBeInTheDocument();
    await userEvent.click(screen.getByText("Advanced settings"));
    expect(screen.getByRole("textbox", { name: /Agent instructions/ })).toHaveValue("Compare only like with like.");

    await userEvent.selectOptions(screen.getByRole("combobox", { name: /Minimum independent reviewers/ }), "3");
    await userEvent.click(screen.getByRole("button", { name: "Save as a new version" }));
    expect(await screen.findByText(/Saved as version 2 by Avery Chen/)).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toMatchObject({ min_reviewers: 3, saved_by: "reviewer-a" });
  });
});
