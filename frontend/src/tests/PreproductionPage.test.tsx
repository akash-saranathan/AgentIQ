import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { FailureItem, MetricSummary, PreprodDashboard, VersionSummary } from "../api/analytics";
import { PreproductionPage } from "../pages/PreproductionPage";

const KEYS = [["factual_accuracy", "Factual accuracy"], ["hallucination_free", "Hallucination-free"],
  ["consistency", "Consistency"], ["tool_trajectory", "Tool trajectory"], ["relevance", "Relevance"],
  ["correct_business_outcome", "Correct business outcome"], ["policy_compliance", "Policy compliance"],
  ["tone_professionalism", "Tone & professionalism"]] as const;

function metrics(over: Record<string, Partial<MetricSummary>> = {}): MetricSummary[] {
  return KEYS.map(([key, label]) => ({
    metric_key: key, label, category: "Technical", method: "Rules", definition: `${label} definition.`,
    pass: 100, fail: 0, na: 0, unavailable: 0, error: 0, denominator: 100, rate: 1, band: "healthy" as const,
    threshold: { healthy_min: 90, soft_min: 85 }, ...over[key],
  }));
}

function version(name: string, over: Partial<VersionSummary> = {}): VersionSummary {
  return { agent_version: name, conversations: 160, evaluated: 160, not_evaluated: 0, complete: 158, incomplete: 2,
    passed: 138, failed: 20, pass_rate: 138 / 158, critical_failures: 0, evaluated_by_cohort: { normal: 80, abnormal: 80 },
    sources: { seeded: 160 }, rubric_versions: ["rubric-1.0"], judge_modes: { offline_fixture: 160 }, metrics: metrics(),
    ...over };
}

const failure = (n: number): FailureItem => ({ conversation_id: `CONV-${n}`, case_key: `PP-000${n}`, source: "seeded",
  scenario_id: "account_inquiry_balances", cohort: "abnormal", agent_version: "assistant-1.1", run_date: "2026-11-20",
  evaluation_id: `EVAL-${n}`, metric_key: "factual_accuracy", severity: "major",
  reason: `Stated amount $4,520.00 matches no tool result (${n}).`, evidence_refs: ["MSG-1"] });

function dashboard(over: Partial<PreprodDashboard> = {}): PreprodDashboard {
  return {
    filters: { candidate_version: "assistant-1.1", baseline_version: "assistant-1.0", source: "seeded", scenario_id: null,
      cohort: null, date_from: null, date_to: null, rubric_version: null },
    options: { agent_versions: ["assistant-1.0", "assistant-1.1"], scenarios: ["account_inquiry_balances"],
      cohorts: ["normal", "abnormal"], sources: ["seeded"], rubric_versions: ["rubric-1.0"], date_min: "2026-11-20",
      date_max: "2026-12-03" },
    source_label: { kind: "seeded", text: "Illustrative seeded data: scripted conversations with planted defects, not live results" },
    thresholds: { version: "thresholds-1.0", metrics: {} },
    candidate: version("assistant-1.1", { metrics: metrics({ factual_accuracy: { pass: 148, fail: 11, denominator: 159,
      na: 1, rate: 148 / 159, band: "soft", threshold: { healthy_min: 95, soft_min: 90 } },
    policy_compliance: { pass: 0, fail: 0, denominator: 0, na: 160, rate: null, band: "no_data" } }) }),
    baseline: version("assistant-1.0", { metrics: metrics({ factual_accuracy: { pass: 151, fail: 8, denominator: 159,
      rate: 151 / 159, band: "healthy" } }) }),
    comparison: { baseline_version: "assistant-1.0", candidate_version: "assistant-1.1", pass_rate_delta_pp: 10,
      metrics: KEYS.map(([key, label]) => ({ metric_key: key, label, candidate_rate: 1, baseline_rate: 1,
        candidate_denominator: 100, baseline_denominator: 100, delta_pp: key === "factual_accuracy" ? -1.9 : 0 })),
      notes: ["Same rubric and the same cohort mix (within 5 points), so the deltas compare like for like."] },
    readiness: { status: "needs_review", reasons: [
      { level: "soft", text: "Factual accuracy is 93.1% (148 of 159), below the healthy level of 95% (soft limit 90%)." },
      { level: "info", text: "2 evaluation(s) are incomplete and are not counted in the conversation pass rate." }],
    threshold_version: "thresholds-1.0", min_cohort_sample: 20, note: "Demo thresholds for illustration. This is not a bank's release approval." },
    by_scenario: [{ scenario_id: "account_inquiry_balances", flow: "account_inquiry", conversations: 32, evaluated: 32,
      passed: 27, failed: 5, incomplete: 0, critical_failures: 0, pass_rate: 27 / 32 }],
    top_failures: [{ metric_key: "factual_accuracy", label: "Factual accuracy", count: 7, critical: 0, share: 0.5,
      examples: [1, 2, 3, 4, 5].map(failure) }],
    failure_count: 14,
    ...over,
  };
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stub(handler: (url: string) => Response | undefined) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url === "/api/analytics/preprod/seed" && init?.method === "POST") return json({ built: 0, seeded_conversations: 320 });
    return handler(url) ?? json({ detail: { code: "NOT_STUBBED", message: url } }, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function ShowUrl() {
  return <output aria-label="URL">{useLocation().search}</output>;
}

function renderAt(url = "/pre-production") {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes><Route path="/pre-production" element={<><PreproductionPage /><ShowUrl /></>} /></Routes>
    </MemoryRouter>,
  );
}

describe("Pre-production (Tab 6)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("seeds, then shows the readiness answer, its reasons, the KPIs and the source label", async () => {
    const fetchMock = stub((url) => (url.startsWith("/api/analytics/preprod") ? json(dashboard()) : undefined));
    renderAt();

    const readiness = await screen.findByRole("region", { name: /Readiness of assistant-1.1/ });
    expect(within(readiness).getByText("Needs review")).toBeInTheDocument();
    expect(within(readiness).getByText(/Factual accuracy is 93.1% \(148 of 159\)/)).toBeInTheDocument();
    expect(within(readiness).getByText(/not a bank's release approval/)).toBeInTheDocument();
    expect(screen.getByText(/Illustrative seeded data: scripted conversations/)).toBeInTheDocument();
    expect(screen.getByText("158 / 2")).toBeInTheDocument();
    expect(screen.getByText(/138 of 158 complete · \+10.0 pp vs assistant-1.0/)).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/analytics/preprod/seed");
  });

  it("plots eight metrics with counts, deltas in points, bands and N/A for a metric with nothing scored", async () => {
    stub((url) => (url.startsWith("/api/analytics/preprod") ? json(dashboard()) : undefined));
    renderAt();

    const chart = await screen.findByRole("list", { name: "Metric pass rates" });
    const rows = within(chart).getAllByRole("listitem");
    expect(rows).toHaveLength(8);
    expect(rows[0]).toHaveAccessibleName(/Factual accuracy: candidate 93.1% \(148 of 159 passed; 1 N\/A not scored\), baseline 95.0%.*Soft breach/);
    expect(within(rows[0]).getByText(/vs 95.0% · −1.9 pp/)).toBeInTheDocument();
    expect(within(rows[0]).getByRole("tooltip", { hidden: true })).toHaveTextContent("Factual accuracy definition.");
    const policy = rows[6];
    expect(within(policy).getByText("N/A")).toBeInTheDocument(); // never 0% or 100%
    expect(within(policy).getByText("No data")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", { name: /Metric pass rates/ });
    expect(within(table).getAllByRole("row")).toHaveLength(9);
    expect(within(table).getByText("93.1% (148 of 159 passed; 1 N/A not scored)")).toBeInTheDocument();
  });

  it("keeps filters in the URL and asks the API for them", async () => {
    const fetchMock = stub((url) => (url.startsWith("/api/analytics/preprod") ? json(dashboard()) : undefined));
    renderAt();
    await screen.findByRole("region", { name: /Readiness/ });

    await userEvent.selectOptions(screen.getByLabelText("Cohort"), "abnormal");
    await userEvent.selectOptions(screen.getByLabelText("Baseline (compare with)"), "");
    expect(screen.getByLabelText("URL")).toHaveTextContent("?cohort=abnormal&baseline=");
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/analytics/preprod?baseline=&cohort=abnormal");
  });

  it("lists failure reasons with links to the trace and the review, and loads the rest on request", async () => {
    const fetchMock = stub((url) => {
      if (url.startsWith("/api/analytics/preprod/failures")) return json({ count: 7, failures: [1, 2, 3, 4, 5, 6, 7].map(failure) });
      if (url.startsWith("/api/analytics/preprod")) return json(dashboard());
      return undefined;
    });
    renderAt("/pre-production?cohort=abnormal");
    await userEvent.click(await screen.findByText(/^Factual accuracy$/, { selector: "summary strong" }));

    const first = screen.getByText("PP-0001").closest("li")!;
    expect(within(first).getByRole("link", { name: "Open trace and evaluation" })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-1");
    expect(within(first).getByRole("link", { name: "Review in Annotation" })).toHaveAttribute("href", "/annotation?case=CONV-1");
    await userEvent.click(screen.getByRole("button", { name: "Show all 7" }));
    expect(await screen.findByText("PP-0007")).toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/analytics/preprod/failures?cohort=abnormal&metric=factual_accuracy");
  });

  it("says so plainly when nothing matches, for executed runs too", async () => {
    stub((url) => (url.startsWith("/api/analytics/preprod") ? json(dashboard({
      filters: { ...dashboard().filters, source: "executed" },
      source_label: { kind: "executed", text: "Executed test runs from Live Testing (live model)" },
      candidate: version("assistant-1.1", { conversations: 0, evaluated: 0, complete: 0, incomplete: 0, passed: 0,
        failed: 0, pass_rate: null, metrics: metrics() }),
      readiness: { ...dashboard().readiness, status: "insufficient_evidence",
        reasons: [{ level: "insufficient", text: "No evaluated conversations match these filters." }] },
    })) : undefined));
    renderAt("/pre-production?source=executed");

    expect(await screen.findByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.getByText(/Executed test runs appear here after a live run in Live Testing/)).toBeInTheDocument();
    expect(screen.getByText("N/A")).toBeInTheDocument(); // the conversation pass rate tile
    expect(screen.queryByRole("list", { name: "Metric pass rates" })).not.toBeInTheDocument();
  });

  it("a bad link is not a dead end: the error offers Reset filters, which loads the default view", async () => {
    stub((url) => {
      if (url.includes("candidate=nope")) return json({ detail: { code: "FILTER_INVALID", message: "Unknown candidate version: nope." } }, 422);
      return url.startsWith("/api/analytics/preprod") ? json(dashboard()) : undefined;
    });
    renderAt("/pre-production?candidate=nope");
    expect(await screen.findByText("Unknown candidate version: nope.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(await screen.findByRole("group", { name: "Dashboard filters" })).toBeInTheDocument();
    expect(screen.getByLabelText("URL")).toHaveTextContent(/^$/);
  });
  it("names what needs attention, keeps an improvement apart from readiness and lists next steps", async () => {
    const improving = dashboard({
      candidate: version("assistant-1.1", { metrics: metrics({ hallucination_free: { pass: 155, fail: 5, denominator: 160,
        rate: 155 / 160, band: "soft", threshold: { healthy_min: 98, soft_min: 95 } } }) }),
      comparison: { ...dashboard().comparison!, metrics: KEYS.map(([key, label]) => ({ metric_key: key, label,
        candidate_rate: 1, baseline_rate: 1, candidate_denominator: 100, baseline_denominator: 100,
        delta_pp: key === "hallucination_free" ? 7.5 : 0 })) },
      top_failures: [{ metric_key: "hallucination_free", label: "Hallucination-free", count: 5, critical: 0, share: 1,
        examples: [] }],
    });
    stub((url) => (url.startsWith("/api/analytics/preprod") ? json(improving) : undefined));
    renderAt();
    const attention = await screen.findByLabelText("Metrics that need attention");
    expect(attention).toHaveTextContent("Needs attention: Hallucination-free");
    expect(attention).toHaveTextContent("Better than assistant-1.0 but still not healthy: Hallucination-free (+7.5 pp).");
    expect(screen.getByText(/Readiness depends only on the candidate's own results/)).toBeInTheDocument();
    const steps = within(screen.getByRole("region", { name: "Next steps" })).getAllByRole("listitem");
    expect(steps[0]).toHaveTextContent("Hallucination-free: 96.9% against a healthy level of 98%. Open its 5 failed "
      + "conversations under Top failure reasons");
    expect(steps.at(-1)).toHaveTextContent("Evaluate the 2 incomplete conversations again");
  });

  it("says when results come from older evaluation logic and re-evaluates the seeded data offline on request", async () => {
    let done = false;
    const versions = (older: number) => ({ current: { evaluator_version: "eval-2.0", rubric_version: "rubric-2.0" },
      older_seeded: older, older_executed: 3, older_versions: ["eval-1.0 / rubric-1.0"] });
    const fetchMock = stub((url) => (url.startsWith("/api/analytics/preprod")
      ? json(dashboard({ evaluation_versions: versions(done ? 0 : 320) })) : undefined));
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/analytics/preprod/seed") return json({ built: 0, seeded_conversations: 320 });
      if (url === "/api/analytics/reevaluate-seeded" && init?.method === "POST") {
        done = true;
        return json({ reevaluated: 320, ...versions(0) });
      }
      return json(dashboard({ evaluation_versions: versions(done ? 0 : 320) }));
    });
    renderAt();
    const note = await screen.findByRole("region", { name: "Evaluation logic" });
    expect(note).toHaveTextContent("323 conversations in the stored data were scored with eval-1.0 / rubric-1.0, not "
      + "the current eval-2.0 / rubric-2.0.");
    expect(note).toHaveTextContent("3 executed test runs keep the older result. Evaluating them again calls the judge model");
    await userEvent.click(within(note).getByRole("button", { name: "Re-evaluate the 320 illustrative conversations" }));
    expect(await screen.findByText("Re-evaluated 320 illustrative conversations. Earlier results are kept.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Next steps" })).toHaveTextContent("Re-evaluate the conversations scored with older");
  });
});
