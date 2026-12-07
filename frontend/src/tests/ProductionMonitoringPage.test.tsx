import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Alert, ProdMetric, ProdWindow, ProductionDashboard, SeriesPoint } from "../api/analytics";
import { ProductionMonitoringPage, shortDate } from "../pages/ProductionMonitoringPage";

const KEYS = [["factual_accuracy", "Factual accuracy"], ["hallucination_free", "Hallucination-free"]] as const;

function metric(key: string, label: string, over: Partial<ProdMetric> = {}): ProdMetric {
  return { metric_key: key, label, pass: 90, fail: 10, na: 0, unavailable: 0, error: 0, denominator: 100, rate: 0.9,
    band: "soft", low_sample: false, ...over };
}

function window(from: string, to: string, days: number, over: Partial<ProdWindow> = {}): ProdWindow {
  return { from, to, days, conversations: days * 12, per_day: 12, evaluated: days * 12, passed: 80, failed: 10,
    incomplete: 2, pass_rate: 80 / 90, critical_failures: 0, cohort_share: { normal: 0.75, abnormal: 0.25 },
    scenario_share: { dispute_pending_charge: 0.2 }, agent_versions: ["assistant-1.1"], rubric_versions: ["rubric-1.0"],
    evaluator_versions: ["eval-1.0"], metrics: KEYS.map(([k, l]) => metric(k, l)), ...over };
}

function point(i: number, rate: number | null, over: Partial<SeriesPoint> = {}): SeriesPoint {
  const day = `2026-11-${String(6 + i).padStart(2, "0")}`;
  return { date: day, conversations: 12, pass: 11, fail: 1, not_scored: 0, unavailable: 0, incomplete: 0, critical: 0,
    rolling: { pass: rate === null ? 0 : Math.round(rate * 50), denominator: rate === null ? 0 : 50, rate, days: Math.min(7, i + 1),
      band: rate === null ? "no_data" : rate >= 0.95 ? "healthy" : rate >= 0.9 ? "soft" : "hard", low_sample: i === 0,
      partial: i < 6 }, ...over };
}

const WINDOWS = [{ value: "7", label: "Last 7 days" }, { value: "14", label: "Last 14 days" }, { value: "21", label: "Last 21 days" },
  { value: "all", label: "All days (overview, no baseline)" }, { value: "custom", label: "Custom range" }];

const ALERTS: Alert[] = [
  { id: "critical:CONV-9", severity: "critical", kind: "critical_incident", metric_key: "policy_compliance",
    title: "P-001 critical incident", summary: "Money moved without a valid customer approval in SP-0324.",
    since: "2026-11-14", affected: null, actions: ["Escalate through the incident process."], conversation_id: "CONV-9",
    case_key: "SP-0324", drill: { metric: "policy_compliance", critical: true } },
  { id: "threshold:factual_accuracy", severity: "serious", kind: "threshold", metric_key: "factual_accuracy",
    title: "Factual accuracy: hard breach", summary: "87.8% (86 of 98) in the last 7 days, against 98.8% in the baseline (−11.0 pp).",
    since: "2026-11-12", when: "Below the healthy level of 95% since 2026-11-12.",
    affected: "10 of 12 failures are in Transaction dispute with abnormal customers.",
    actions: ["Review the failing cohort in Annotation and confirm the failures by hand.",
      "If the drop is confirmed, consider rollback through the approved change process. Nothing is rolled back automatically."],
    drill: { metric: "factual_accuracy", critical: false } },
  { id: "threshold:hallucination_free", severity: "warning", kind: "threshold", metric_key: "hallucination_free",
    title: "Hallucination-free: soft breach", summary: "95.4% in the last 7 days.", since: "2026-11-13", affected: null,
    actions: ["Validate the evaluator."], drill: { metric: "hallucination_free", critical: false } },
  { id: "coverage:incomplete", severity: "info", kind: "coverage", metric_key: null, title: "Incomplete evaluation coverage",
    summary: "14 of 98 conversations have metrics that could not be scored.", since: "2026-11-15", affected: null,
    actions: ["Re-run the evaluation for those days."], drill: null },
];

function dashboard(over: Partial<ProductionDashboard> = {}): ProductionDashboard {
  return {
    filters: { window: "7", window_days: 7, date_from: null, date_to: null, agent_version: null, scenario_id: null, cohort: null,
      source: "seeded", metric: "factual_accuracy" },
    options: { agent_versions: ["assistant-1.1"], scenarios: ["dispute_pending_charge"], cohorts: ["normal", "abnormal"],
      sources: ["seeded"], windows: WINDOWS, metrics: KEYS.map(([k, l]) => ({ metric_key: k, label: l })) },
    source_label: { kind: "seeded", text: "Simulated production: illustrative seeded records with planned changes, not live traffic" },
    data_range: { from: "2026-11-06", to: "2026-11-15" },
    baseline: window("2026-11-06", "2026-11-08", 3),
    current: window("2026-11-09", "2026-11-15", 7, { per_day: 14, critical_failures: 1 }),
    comparability: { comparable: true, notes: [
      { level: "ok", text: "Same agent version (assistant-1.1), rubric (rubric-1.0), evaluator (eval-1.0) and policy (P-001/1.1) in both windows." },
      { level: "info", text: "Customer mix changed: abnormal customers were 25.0% of conversations in the baseline and 50.0% now." }] },
    thresholds: { version: "thresholds-1.0", min_sample: 20, rolling_days: 7 },
    metric: { metric_key: "factual_accuracy", label: "Factual accuracy", definition: "Every amount matches a tool result.",
      threshold: { healthy_min: 95, soft_min: 90 }, baseline: metric("factual_accuracy", "Factual accuracy", { pass: 165, fail: 2, denominator: 167, rate: 165 / 167, band: "healthy" }),
      current: metric("factual_accuracy", "Factual accuracy", { pass: 86, fail: 12, denominator: 98, rate: 86 / 98, band: "hard" }),
      delta_pp: -11.0, mix_adjusted_rate: 0.938 },
    pass_rate_delta_pp: -14.6,
    series: [point(0, 1), point(1, 0.99), point(2, null, { conversations: 0, pass: 0, fail: 0 }), point(3, 0.97), point(4, 0.95),
      point(5, 0.93), point(6, 0.91), point(7, 0.9, { critical: 1 }), point(8, 0.89, { unavailable: 11, not_scored: 11, incomplete: 10 }), point(9, 0.878)],
    breakdown: [
      { group: "cohort", key: "normal", label: "Normal customers", baseline: { pass: 125, fail: 0, denominator: 125, rate: 1, band: "healthy" },
        current: { pass: 49, fail: 0, denominator: 49, rate: 1, band: "healthy" }, delta_pp: 0, low_sample: false },
      { group: "cohort", key: "abnormal", label: "Abnormal customers", baseline: { pass: 40, fail: 2, denominator: 42, rate: 40 / 42, band: "soft" },
        current: { pass: 37, fail: 12, denominator: 49, rate: 37 / 49, band: "hard" }, delta_pp: -19.7, low_sample: false },
      { group: "scenario", key: "dispute_pending_charge", label: "Transaction dispute", baseline: { pass: 3, fail: 0, denominator: 3, rate: 1, band: "healthy" },
        current: { pass: 0, fail: 0, denominator: 0, rate: null, band: "no_data" }, delta_pp: null, low_sample: true },
    ],
    alerts: ALERTS,
    note: "Simulated production for illustration: no real deployment or customer traffic. A drop is observed performance, not a proven cause.",
    ...over,
  };
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stub(handler: (url: string) => Response | undefined) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url === "/api/analytics/production/seed" && init?.method === "POST") return json({ built: 0, seeded_conversations: 385 });
    return handler(url) ?? json({ detail: { code: "NOT_STUBBED", message: url } }, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function ShowUrl() {
  return <output aria-label="URL">{useLocation().search}</output>;
}

function renderAt(url = "/production-monitoring") {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes><Route path="/production-monitoring" element={<><ProductionMonitoringPage /><ShowUrl /></>} /></Routes>
    </MemoryRouter>,
  );
}

const dashboardOnly = (body = dashboard()) => (url: string) =>
  (url.startsWith("/api/analytics/production") && !url.includes("/failures") ? json(body) : undefined);

describe("Production Monitoring (Tab 7)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("a bad link is not a dead end: the error offers Reset filters, which loads the default view", async () => {
    stub((url) => {
      if (url.includes("version=nope")) return json({ detail: { code: "FILTER_INVALID", message: "Unknown version: nope." } }, 422);
      return dashboardOnly()(url);
    });
    renderAt("/production-monitoring?version=nope");
    expect(await screen.findByText("Unknown version: nope.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(await screen.findByRole("group", { name: "Monitoring filters" })).toBeInTheDocument();
    expect(screen.getByLabelText("URL")).toHaveTextContent(/^$/);
  });

  it("seeds, then shows the simulation label, what is compared, the KPIs and the alerts in order of severity", async () => {
    const fetchMock = stub(dashboardOnly());
    renderAt();

    const alerts = await screen.findByRole("region", { name: /Alerts and investigation \(4\)/ });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/analytics/production/seed");
    expect(screen.getByTestId("source-label")).toHaveTextContent("not live traffic");
    expect(screen.getByRole("heading", { level: 2, name: /Baseline Nov 6–Nov 8 \(3 days, 36 conversations\) vs current Nov 9–Nov 15/ })).toBeInTheDocument();
    expect(screen.getByText(/abnormal customers were 25.0% of conversations in the baseline and 50.0% now/)).toBeInTheDocument();
    expect(screen.getByText("87.8%")).toBeInTheDocument();
    expect(screen.getByText(/86 of 98 · −11.0 pp vs 98.8% · Hard breach/)).toBeInTheDocument();
    expect(screen.getByText("1 critical · 1 serious · 1 warning")).toBeInTheDocument();

    const items = within(alerts).getAllByRole("listitem").filter((li) => li.classList.contains("alert-item"));
    expect(items.map((li) => li.querySelector("strong")?.textContent)).toEqual([
      "P-001 critical incident", "Factual accuracy: hard breach", "Hallucination-free: soft breach", "Incomplete evaluation coverage"]);
    expect(within(items[0]).getByText(/Critical/)).toBeInTheDocument();
    expect(within(items[1]).getByText("When:").parentElement).toHaveTextContent("Below the healthy level of 95% since 2026-11-12.");
    expect(within(items[1]).getByText("Where:").parentElement).toHaveTextContent("Transaction dispute with abnormal customers");
    expect(within(items[1]).getByText(/approved change process. Nothing is rolled back automatically/)).toBeInTheDocument();
    expect(within(items[0]).getByRole("link", { name: "Open trace and evaluation" })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-9");
    expect(within(items[0]).getByRole("link", { name: "Review in Annotation" })).toHaveAttribute("href", "/annotation?case=CONV-9");
    expect(screen.getByText(/At the baseline's cohort mix, the current rate would be 93.8%/)).toBeInTheDocument();
  });

  it("draws the series with thresholds and events, reads each day by keyboard, and has a table view", async () => {
    stub(dashboardOnly());
    renderAt();

    const chart = await screen.findByRole("group", { name: /Factual accuracy, 7-day rolling pass rate from Nov 6 to Nov 15: 100.0% at the start, 87.8% at the end/ });
    const svg = chart.querySelector("svg")!;
    expect(svg.querySelectorAll(".ts-line")).toHaveLength(2); // the day without a rate breaks the line
    expect(svg.querySelectorAll(".ts-hollow")).toHaveLength(1); // the low-sample day
    expect(svg.querySelector(".ts-event-mark--critical")?.textContent).toBe("✕");
    expect(within(chart).getByText("Healthy 95%")).toBeInTheDocument();
    expect(within(chart).getByText("Hard limit 90%")).toBeInTheDocument();
    expect(within(chart).getByText("Current (7 days)")).toBeInTheDocument();

    fireEvent.focus(chart);
    expect(screen.getByText(/Nov 15: Factual accuracy 7-day rate 87.8%/)).toBeInTheDocument();
    fireEvent.keyDown(chart, { key: "ArrowLeft" });
    expect(screen.getByText(/Nov 14: .*10 evaluations incomplete; 11 Factual accuracy results not scored \(judge unavailable\)/)).toBeInTheDocument();
    fireEvent.keyDown(chart, { key: "Home" });
    expect(screen.getByText(/Nov 6: .*low sample \(under 20 scored\)/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", { name: /daily counts and the 7-day rolling pass rate/ });
    expect(within(table).getAllByRole("row")).toHaveLength(11);
    expect(within(table).getByText("1 critical")).toBeInTheDocument();
  });

  it("compares baseline and current within each cohort and scenario, with N/A and low samples marked", async () => {
    stub(dashboardOnly());
    renderAt();

    const cohorts = await screen.findByRole("list", { name: "Factual accuracy by cohort, baseline and current" });
    const abnormal = within(cohorts).getAllByRole("listitem")[1];
    expect(abnormal).toHaveAccessibleName(/Abnormal customers: baseline 95.2% \(40 of 42\), current 75.5% \(37 of 49\), change −19.7 pp/);
    const scenarios = screen.getByRole("list", { name: "Factual accuracy by scenario, baseline and current" });
    const dispute = within(scenarios).getAllByRole("listitem")[0];
    expect(within(dispute).getAllByText("N/A")[0]).not.toHaveAttribute("role"); // never 0%
    expect(dispute.querySelector(".viz-row__values")).toHaveTextContent("100.0% → N/A")
    expect(within(dispute).getByText(/low sample/)).toBeInTheDocument();
  });

  it("keeps filters in the URL, asks the API for them, and plots an alert's metric", async () => {
    const fetchMock = stub(dashboardOnly());
    renderAt();
    await screen.findByRole("region", { name: /Alerts/ });

    await userEvent.selectOptions(screen.getByLabelText("Cohort"), "abnormal");
    await userEvent.selectOptions(screen.getByLabelText("Current window"), "14");
    expect(screen.getByLabelText("URL")).toHaveTextContent("?cohort=abnormal&window=14");
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/analytics/production?window=14&cohort=abnormal");

    await userEvent.click(screen.getByRole("button", { name: "Plot this metric" }));
    expect(screen.getByLabelText("URL")).toHaveTextContent("metric=hallucination_free");
  });

  it("offers a custom range that starts from the window on screen, keeps it in the URL and asks the API for it", async () => {
    const fetchMock = stub((url) => {
      if (url.includes("date_from=2026-11-12&date_to=2026-11-10")) {
        return json({ detail: { code: "FILTER_INVALID", message: "The start date is after the end date." } }, 422);
      }
      if (url.includes("window=custom")) {
        const from = new URL(url, "http://x").searchParams.get("date_from") as string;
        const to = new URL(url, "http://x").searchParams.get("date_to") as string;
        return json(dashboard({ filters: { ...dashboard().filters, window: "custom", window_days: 3, date_from: from, date_to: to },
          current: window(from, to, 3) }));
      }
      return dashboardOnly()(url);
    });
    renderAt("/production-monitoring?cohort=abnormal");
    await screen.findByRole("region", { name: /Alerts/ });
    expect(screen.queryByLabelText("From")).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Current window"), "custom");
    expect(screen.getByLabelText("URL")).toHaveTextContent("?cohort=abnormal&window=custom&date_from=2026-11-09&date_to=2026-11-15");
    expect(screen.getByLabelText("From")).toHaveValue("2026-11-09");
    expect(screen.getByLabelText("To")).toHaveAttribute("max", "2026-11-15");

    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-11-12" } });
    expect(await screen.findByText(/Nov 12–Nov 15 \(3 days/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([u]) => String(u)))
      .toContain("/api/analytics/production?window=custom&date_from=2026-11-12&date_to=2026-11-15&cohort=abnormal");
    expect(screen.getByText("Factual accuracy, Nov 12–Nov 15")).toBeInTheDocument();

    // A start after the end is refused by the API; the choice stays on screen with the reason.
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-11-10" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("The start date is after the end date.");
    expect(screen.getByLabelText("To")).toHaveValue("2026-11-10");

    // Any other choice drops the dates.
    await userEvent.selectOptions(screen.getByLabelText("Current window"), "21");
    expect(screen.getByLabelText("URL")).toHaveTextContent(/^\?cohort=abnormal&window=21$/);
  });

  it("shows All days as an overview with no baseline comparison", async () => {
    stub(dashboardOnly(dashboard({ baseline: null, metric: { ...dashboard().metric, baseline: null, delta_pp: null },
      pass_rate_delta_pp: null, filters: { ...dashboard().filters, window: "all", window_days: 10 },
      current: window("2026-11-06", "2026-11-15", 10),
      comparability: { comparable: false, notes: [{ level: "info", text: "All days is an overview of the whole dataset: there is no baseline, so nothing is compared." }] } })));
    renderAt("/production-monitoring?window=all");

    expect(await screen.findByRole("heading", { name: /Overview of all days: Nov 6–Nov 15 \(10 days, 120 conversations\), no baseline comparison/ }))
      .toBeInTheDocument();
    expect(screen.getByLabelText("Current window")).toHaveValue("all");
    expect(screen.getByText("Factual accuracy, all 10 days")).toBeInTheDocument();
    expect(screen.getAllByText(/no baseline/).length).toBeGreaterThan(1);
    expect(screen.getByRole("heading", { name: "Factual accuracy: within each group (no baseline to compare)" })).toBeInTheDocument();
  });

  it("opens the failures behind an alert with links to each record", async () => {
    const failure = { conversation_id: "CONV-3", case_key: "SP-0300", source: "seeded", scenario_id: "dispute_pending_charge",
      cohort: "abnormal", agent_version: "assistant-1.1", run_date: "2026-11-14", evaluation_id: "EVAL-3",
      metric_key: "factual_accuracy", severity: "major", reason: "Stated amount $191.99 matches no tool result.", evidence_refs: [] };
    const fetchMock = stub((url) => (url.startsWith("/api/analytics/production/failures")
      ? json({ count: 1, failures: [failure], period: { name: "current", from: "2026-11-09", to: "2026-11-15", days: 7 } })
      : dashboardOnly()(url)));
    renderAt("/production-monitoring?cohort=abnormal&metric=factual_accuracy");
    const alerts = await screen.findByRole("region", { name: /Alerts/ });

    await userEvent.click(within(alerts).getAllByRole("button", { name: "Show the failures" })[0]);
    const list = await screen.findByRole("list", { name: "Failures behind: Factual accuracy: hard breach" });
    expect(within(list).getByText("SP-0300")).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "Open trace and evaluation" })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-3");
    expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/analytics/production/failures?cohort=abnormal&metric=factual_accuracy");
  });

  it("says so plainly when no records match, and never claims live traffic", async () => {
    stub(dashboardOnly(dashboard({ baseline: null, current: null, series: [], breakdown: [], alerts: [],
      filters: { ...dashboard().filters, source: "executed" },
      source_label: { kind: "executed", text: "Simulated production, executed runs only. Live Testing runs are pre-production, so none are expected here." } })));
    renderAt("/production-monitoring?source=executed");

    expect(await screen.findByText("No simulated production records")).toBeInTheDocument();
    expect(screen.getByText(/Live Testing runs are pre-production, so none are labelled simulated production/)).toBeInTheDocument();
    expect(screen.getByTestId("source-label")).toHaveTextContent(/^Simulated production/);
    expect(screen.queryByText(/live traffic(?! )/)).not.toBeInTheDocument();
  });

  it("formats calendar days without shifting them across time zones", () => {
    expect(shortDate("2026-12-01")).toBe("Dec 1");
    expect(shortDate("2026-11-06")).toBe("Nov 6");
  });
  it("shows every metric's health, the rule-based findings, and open alerts apart from information notes", async () => {
    const data = dashboard({
      current: window("2026-11-09", "2026-11-15", 7, { per_day: 14, critical_failures: 1, metrics: KEYS.map(([k, l]) =>
        metric(k, l, k === "factual_accuracy" ? { pass: 86, denominator: 98, rate: 86 / 98, band: "hard" }
          : { pass: 100, fail: 0, rate: 1, band: "healthy" })) }),
      baseline: window("2026-11-06", "2026-11-08", 3, { metrics: KEYS.map(([k, l]) =>
        metric(k, l, { pass: 100, fail: 0, rate: 1, band: "healthy" })) }),
      alert_counts: { open: 3, critical: 1, informational: 1, total: 4 },
      insights: [
        { kind: "observed", metric_key: "factual_accuracy", text: "Factual accuracy fell from 100.0% to 87.8%, −12.2 pp." },
        { kind: "concentration", metric_key: "factual_accuracy", text: "10 of 12 factual accuracy failures occurred in transaction dispute conversations with abnormal customers." },
        { kind: "caution", text: "This shows where the change is, not why." },
      ],
    });
    stub((url) => (url.startsWith("/api/analytics/production") ? json(data) : undefined));
    renderAt();

    const health = await screen.findByRole("table", { name: "Metric health: current window against the baseline" });
    const rows = within(health).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(KEYS.length); // one row per metric the API returns (all eight in the app)
    expect(rows[0]).toHaveTextContent("Factual accuracy");
    expect(rows[0]).toHaveTextContent("87.8% (86 of 98)");
    expect(rows[0]).toHaveTextContent("−12.2 pp");
    expect(rows[0]).toHaveTextContent("Hard breach");
    expect(within(rows[1]).getByRole("button", { name: "Plot Hallucination-free" })).toBeInTheDocument();

    const findings = screen.getByRole("region", { name: /What the numbers show/ });
    expect(within(findings).getByText("Observed change")).toBeInTheDocument();
    expect(within(findings).getByText("Where failures sit")).toBeInTheDocument();
    expect(within(findings).getByText(/This shows where the change is, not why/)).toBeInTheDocument();

    const alerts = screen.getByRole("region", { name: /Alerts and investigation/ });
    expect(within(alerts).getByText(/3 open alerts need action/)).toHaveTextContent(
      "1 information note (evaluation coverage or small samples) is listed apart and not counted.");
    expect(within(within(alerts).getByRole("list", { name: "Open alerts" })).getAllByRole("listitem")
      .filter((li) => li.classList.contains("alert-item"))).toHaveLength(3);
    expect(within(within(alerts).getByRole("list", { name: "Information notes" })).getByText("Incomplete evaluation coverage"))
      .toBeInTheDocument();
    expect(screen.getByText("Critical incidents").parentElement).toHaveTextContent("1");
    expect(screen.getByLabelText("Periods in view")).toHaveTextContent("Current Nov 9–Nov 15 · baseline Nov 6–Nov 8 · Factual accuracy");
  });
});
