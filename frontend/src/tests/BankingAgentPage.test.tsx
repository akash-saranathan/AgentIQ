import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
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

  it("with the API down: one error with Try again, no endless loading and no claim about the model", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 502 })));
    renderPage();
    expect(await screen.findByText("Could not load scenarios")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("Loading scenarios…")).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Customer scenario" })).not.toBeInTheDocument();
    expect(screen.queryByText(/live model/)).not.toBeInTheDocument();
  });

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

  it("shows the message at once with a replying status, and ending the conversation links to review", async () => {
    let release: (r: Response) => void = () => undefined;
    const reply = new Promise<Response>((resolve) => { release = resolve; });
    const replyBody = { conversation_id: "CONV-TEST1", reply: { seq: 3, actor: "agent1", content: "Hi.", created_at: "t" },
      pending_action: null, tool_calls: [] };
    const after = { ...started, messages: [...started.messages,
      { seq: 2, actor: "customer", content: "Hello there", created_at: "t" }, { seq: 3, actor: "agent1", content: "Hi.", created_at: "t" }] };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations") && init?.method === "POST") return json(started, 201);
      if (url.endsWith("/messages")) return reply;
      if (url.endsWith("/complete")) return json({ ...after, status: "completed" });
      if (url.endsWith("/api/conversations/CONV-TEST1")) return json(after);
      return json({}, 404);
    }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start conversation" }));
    await userEvent.type(await screen.findByRole("textbox", { name: "Your message" }), "Hello there");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Assistant is replying…")).toBeInTheDocument();
    expect(screen.getByText("Hello there")).toBeInTheDocument(); // before the server answered
    expect(screen.getByRole("textbox", { name: "Your message" })).toHaveValue("");

    release(json(replyBody));
    expect(await screen.findByText("Hi.")).toBeInTheDocument();
    expect(screen.queryByText("Assistant is replying…")).not.toBeInTheDocument();
    expect(screen.getByText("No tool calls in the last reply.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "End conversation" }));
    expect(await screen.findByText(/Conversation ended\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review in Annotation" })).toHaveAttribute("href", "/annotation?case=CONV-TEST1");
    expect(screen.queryByRole("textbox", { name: "Your message" })).not.toBeInTheDocument();
  });

  it("the approval panel shows the amount, both accounts and the expiry, and only this reply's tool calls", async () => {
    const pending = { action_id: "PA-1", action_type: "payment", amount: "$500.00", expires_at: "2026-11-05T14:30:00+00:00",
      source: "Everyday Checking (••••1001)", target: "Rewards Card (••••4242)" };
    const replyBody = {
      conversation_id: "CONV-TEST1",
      reply: { seq: 3, actor: "agent1", content: "Please confirm: pay $500.00 …", created_at: "t" },
      pending_action: pending,
      tool_calls: [{ tool_name: "prepare_payment", origin: "model", status: "ok", error_code: null }],
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations") && init?.method === "POST") return json(started, 201);
      if (url.endsWith("/messages")) return json(replyBody);
      if (url.endsWith("/api/conversations/CONV-TEST1")) return json({ ...started, pending_action: pending });
      return json({}, 404);
    }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start conversation" }));
    await userEvent.type(await screen.findByRole("textbox", { name: "Your message" }), "Pay 500 on my card");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    const panel = await screen.findByText("Awaiting your approval");
    const box = panel.closest(".proposal") as HTMLElement;
    expect(box).toHaveTextContent("Card payment$500.00FromEveryday Checking (••••1001)ToRewards Card (••••4242)Expires14:30 UTC");
    expect(screen.getByText("prepare_payment · succeeded")).toBeInTheDocument();
    expect(screen.getAllByText(/· succeeded$/)).toHaveLength(1);
  });
});
