import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EvaluationPanel } from "../pages/EvaluationPanel";

const KEYS = [
  ["factual_accuracy", "Factual accuracy", "Technical"],
  ["hallucination_free", "Hallucination-free", "Technical"],
  ["consistency", "Consistency", "Technical"],
  ["tool_trajectory", "Tool trajectory", "Technical"],
  ["relevance", "Relevance", "Business"],
  ["correct_business_outcome", "Correct business outcome", "Business"],
  ["policy_compliance", "Policy compliance", "Business"],
  ["tone_professionalism", "Tone & professionalism", "Business"],
] as const;

function record(overrides: Record<string, unknown> = {}) {
  return {
    evaluation_id: "EVAL-1",
    conversation_id: "CONV-T1",
    version: 1,
    evaluator_version: "eval-1.0",
    rubric_version: "rubric-1.0",
    input_hash: "abc",
    verdict: "INCOMPLETE",
    critical_failure: false,
    judge_mode: "unavailable",
    illustrative_pass_rate: 0.5,
    fixture_label: null,
    created_at: "t",
    metrics: KEYS.map(([key, label, category]) => ({
      metric_key: key,
      label,
      category,
      method: "Rules",
      status: key === "relevance" ? "unavailable" : "pass",
      score: null,
      reason: "Checked.",
      evidence_refs: [],
      severity: "none",
    })),
    ...overrides,
  };
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Evaluation panel (Tab 2, part B)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("runs the evaluation and shows all eight metrics with status and method", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return json(record());
      return json({ evaluations: [] });
    }));
    render(<EvaluationPanel conversationId="CONV-T1" />);
    expect(await screen.findByText("Not run yet")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Evaluate conversation" }));

    expect(await screen.findByText("INCOMPLETE")).toBeInTheDocument();
    expect(screen.getByText(/Judge: not configured/)).toBeInTheDocument();
    const items = within(screen.getByRole("list", { name: "Metric results" })).getAllByRole("listitem");
    expect(items).toHaveLength(8);
    expect(items[0]).toHaveTextContent("Factual accuracy");
    expect(items[0]).toHaveTextContent("Technical · Rules");
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText("Illustrative pass rate (not the verdict): 50%")).toBeInTheDocument();
  });

  it("shows a critical policy failure as an alert that cannot be averaged away", async () => {
    const critical = record({
      verdict: "FAIL",
      critical_failure: true,
      judge_mode: "offline_fixture",
      fixture_label: "historical_bad: unauthorized execution",
    });
    vi.stubGlobal("fetch", vi.fn(async () => json({ evaluations: [critical] })));
    render(<EvaluationPanel conversationId="CONV-T1" />);

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Critical policy failure"));
    expect(screen.getByText("FAIL")).toBeInTheDocument();
    // The source shows as a readable tag, not the raw label.
    expect(screen.getByText("Historical flawed trace")).toBeInTheDocument();
    expect(screen.queryByText(/historical_bad/)).not.toBeInTheDocument();
    expect(screen.getByText(/offline double/)).toBeInTheDocument();
  });

  it("shows an honest error when the evaluation cannot run", async () => {
    vi.stubGlobal("fetch", vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? json({ detail: { code: "CONVERSATION_NOT_FOUND", message: "No conversation with that ID." } }, 404)
        : json({ evaluations: [] })));
    render(<EvaluationPanel conversationId="CONV-NOPE" />);

    await userEvent.click(await screen.findByRole("button", { name: "Evaluate conversation" }));
    expect(await screen.findByText("No conversation with that ID.")).toBeInTheDocument();
  });
});
