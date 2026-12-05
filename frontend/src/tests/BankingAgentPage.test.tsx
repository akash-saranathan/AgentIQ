import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BankingAgentPage } from "../pages/BankingAgentPage";

const scenarios = {
  scenarios: [
    { scenario_id: "account_inquiry_balances", flow: "account_inquiry", flow_label: "Account inquiry", variant: "standard" },
  ],
};

const started = {
  conversation_id: "CONV-TEST1",
  scenario_id: "account_inquiry_balances",
  status: "active",
  runtime_mode: "live_model",
  model: { provider: "gemini", model_id: "test-model" },
  created_at: "2026-12-01T09:00:00+00:00",
  messages: [{ seq: 1, actor: "agent1", content: "Hello, I'm the Meridian Bank assistant.", created_at: "t" }],
  pending_action: null,
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <BankingAgentPage />
    </MemoryRouter>,
  );
}

describe("Banking Agent page (Tab 1)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("explains honestly when the live model is not configured", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations") && init?.method === "POST") {
        return json({ detail: { code: "PROVIDER_NOT_CONFIGURED", message: "The live model is not configured." } }, 503);
      }
      return json({}, 404);
    }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start conversation" }));
    expect(await screen.findByText("The live model is not configured.")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Your message" })).not.toBeInTheDocument();
  });

  it("starts a conversation, shows the transcript, and sends a message", async () => {
    const replyBody = {
      conversation_id: "CONV-TEST1",
      reply: { seq: 3, actor: "agent1", content: "Your checking balance is $4,250.00.", created_at: "t" },
      pending_action: null,
      tool_calls: [{ tool_name: "get_balance", origin: "model", status: "ok", error_code: null }],
    };
    const viewAfter = {
      ...started,
      messages: [
        ...started.messages,
        { seq: 2, actor: "customer", content: "What is my balance?", created_at: "t" },
        { seq: 3, actor: "agent1", content: "Your checking balance is $4,250.00.", created_at: "t" },
      ],
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations") && init?.method === "POST") return json(started, 201);
      if (url.endsWith("/messages")) return json(replyBody);
      if (url.endsWith("/api/conversations/CONV-TEST1")) return json(viewAfter);
      return json({}, 404);
    }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start conversation" }));
    expect(await screen.findByText(/Hello, I'm the Meridian Bank assistant/)).toBeInTheDocument();

    await userEvent.type(screen.getByRole("textbox", { name: "Your message" }), "What is my balance?");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(screen.getByText("Your checking balance is $4,250.00.")).toBeInTheDocument());
    expect(screen.getByText("get_balance · succeeded")).toBeInTheDocument();
  });
});
