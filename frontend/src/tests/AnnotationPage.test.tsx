import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnnotationPage } from "../pages/AnnotationPage";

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
    status: "not_started", revision: 0, submitted_at: null, updated_at: null,
    payload: { ratings: {}, error_labels: [], severity: null, expected_correction: null, comment: null },
  },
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
    review_status: "not_started", review_revision: 0,
  }],
  counts: { total: 1, not_started: 1, draft: 0, submitted: 0 },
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
    expect(screen.getByText("0 submitted · 0 draft · 1 not started", { exact: false })).toBeInTheDocument();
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
      if (url.endsWith("/draft") && init?.method === "PUT") {
        return json({ status: "draft", revision: 1, payload: detail.review.payload, submitted_at: null, updated_at: "t" });
      }
      if (url.endsWith("/submit")) {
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
});
