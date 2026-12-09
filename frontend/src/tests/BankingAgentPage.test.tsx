import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BankingAgentPage } from "../pages/BankingAgentPage";

const scenarios = {
  scenarios: [
    { scenario_id: "account_inquiry_balances", flow: "account_inquiry", flow_label: "Account inquiry", variant: "standard" },
    { scenario_id: "card_payment_success", flow: "credit_card_payment", flow_label: "Credit card payment", variant: "standard" },
  ],
};

const started = {
  conversation_id: "CONV-TEST1",
  scenario_id: "account_inquiry_balances",
  status: "active",
  runtime_mode: "live_model",
  model: { provider: "gemini", model_id: "test-model" },
  created_at: "2026-12-01T09:00:00+00:00",
  messages: [{ seq: 1, actor: "agent1", content: "Hello, I'm your banking assistant.", created_at: "t" }],
  pending_action: null,
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderPage(path = "/banking-agent") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <BankingAgentPage />
    </MemoryRouter>,
  );
}

describe("Banking Agent page (Tab 1)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    window.localStorage.clear();
  });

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
    expect(await screen.findByText(/Hello, I'm your banking assistant/)).toBeInTheDocument();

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

    await userEvent.click(screen.getByRole("button", { name: "End chat" }));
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

  it("suggests first questions under the greeting, sends one when picked, and offers Yes / No while an approval waits", async () => {
    const pending = { action_id: "PA-1", action_type: "payment", amount: "$500.00", expires_at: "2026-11-05T14:30:00+00:00",
      source: "Everyday Checking (...1001)", target: "Rewards Card (...4242)" };
    const after = { ...started, pending_action: pending, messages: [...started.messages,
      { seq: 2, actor: "customer", content: "Pay my credit card", created_at: "t" },
      { seq: 3, actor: "agent1", content: "Please confirm: pay $500.00 from Everyday Checking (...1001).", created_at: "t" }] };
    const sent: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations") && init?.method === "POST") return json(started, 201);
      if (url.endsWith("/messages")) {
        sent.push((JSON.parse(String(init?.body)) as { content: string }).content);
        return json({ conversation_id: "CONV-TEST1", reply: after.messages[2], pending_action: pending, tool_calls: [] });
      }
      if (url.endsWith("/api/conversations/CONV-TEST1")) return json(after);
      return json({}, 404);
    }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start conversation" }));

    const starters = await screen.findByRole("group", { name: "Suggested replies" });
    expect(within(starters).getAllByRole("button").map((b) => b.textContent))
      .toEqual(["Check my balance", "Show my recent transactions", "Pay my credit card", "Transfer money", "Dispute a charge"]);
    await userEvent.click(within(starters).getByRole("button", { name: "Pay my credit card" }));
    expect(sent).toEqual(["Pay my credit card"]);

    // The approval is waiting: the suggestions are now the two answers it accepts.
    const answers = await screen.findByRole("group", { name: "Suggested replies" });
    await waitFor(() => expect(within(answers).getAllByRole("button").map((b) => b.textContent)).toEqual(["Yes", "No"]));
  });

  it("shows replies without Markdown leftovers, and account numbers the way banks write them", async () => {
    const raw = "Here are your balances:\n\n* **Everyday Checking** (`****4821`): $4,250.00\n* **Standard Savings** (\\*\\*\\*\\*9174): $12,800.00";
    const view = { ...started, conversation_id: "CONV-MD", messages: [...started.messages,
      { seq: 2, actor: "customer", content: "Balances?", created_at: "t" }, { seq: 3, actor: "agent1", content: raw, created_at: "t" }] };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.endsWith("/api/conversations/CONV-MD")) return json(view);
      return json({}, 404);
    }));
    renderPage("/banking-agent?conversation=CONV-MD");

    expect(await screen.findByText("Everyday Checking (...4821): $4,250.00")).toBeInTheDocument();
    expect(screen.getByText("Standard Savings (...9174): $12,800.00")).toBeInTheDocument();
    expect(screen.getByRole("log", { name: "Transcript" })).not.toHaveTextContent(/[`\\*]/);
  });
});

describe("Banking Agent page: restoring conversations (BUG-002)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  const pending = { action_id: "PA-1", action_type: "payment", amount: "$500.00", expires_at: "2026-11-05T14:30:00+00:00",
    source: "Everyday Checking (••••1001)", target: "Rewards Card (••••4242)" };
  const active = { ...started, conversation_id: "CONV-OPEN", scenario_id: "card_payment_success", pending_action: pending,
    messages: [...started.messages,
      { seq: 2, actor: "customer", content: "Pay 500 on my card", created_at: "t" },
      { seq: 3, actor: "agent1", content: "Please confirm: pay $500.00 from Everyday Checking", created_at: "t" }] };
  const ended = { ...started, conversation_id: "CONV-DONE", status: "completed",
    messages: [...started.messages, { seq: 2, actor: "customer", content: "Old question", created_at: "t" },
      { seq: 3, actor: "agent1", content: "Old answer", created_at: "t" }] };
  type Listable = { conversation_id: string; scenario_id: string; status: string; messages: unknown[] };
  const listed = (c: Listable, status = c.status) => ({ id: c.conversation_id, scenario_id: c.scenario_id, status,
    runtime_mode: "live_model", environment: "manual_demo", fixture_label: null, model_id: "test-model",
    created_at: "2026-12-06T10:00:00+00:00", last_message_at: "2026-12-06T10:05:00+00:00",
    message_count: c.messages.length, event_count: 9,
    first_customer_message: (c.messages as { actor: string; content: string }[]).find((m) => m.actor === "customer")?.content ?? null });
  const empty = { ...started, conversation_id: "CONV-EMPTY" };

  function backend(views: Record<string, unknown>, calls: string[]) {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.includes("/api/conversations?source=chat")) {
        return json({ conversations: [listed(active), listed(ended), listed(empty)] });
      }
      if (url.endsWith("/api/conversations") && init?.method === "POST") return json(started, 201);
      const id = url.split("/api/conversations/")[1];
      if (id && views[id]) return json(views[id]);
      return json({ detail: { code: "CONVERSATION_NOT_FOUND", message: "No conversation with that ID." } }, 404);
    }));
  }

  it("coming back to the tab shows the same conversation, with its pending approval, read from the backend only", async () => {
    const calls: string[] = [];
    backend({ "CONV-OPEN": active }, calls);
    window.localStorage.setItem("agentiq.bankingAgent.conversationId", "CONV-OPEN");
    renderPage();
    expect(await screen.findByText("Please confirm: pay $500.00 from Everyday Checking")).toBeInTheDocument();
    expect(screen.getByText("Pay 500 on my card")).toBeInTheDocument();
    expect(screen.getByText("Awaiting your approval")).toBeInTheDocument();
    expect(screen.getByText(/Card payment ·/)).toHaveTextContent("CONV-OPEN");
    expect(screen.getByRole("combobox", { name: "Customer scenario" })).toHaveValue("card_payment_success");
    expect(screen.getByRole("textbox", { name: "Your message" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "New conversation" })).toBeInTheDocument();
    // Restoring only reads: nothing is posted, so no message, conversation or payment can be repeated.
    expect(calls.filter((c) => !c.startsWith("GET"))).toEqual([]);
    expect(screen.getAllByText("Pay 500 on my card")).toHaveLength(1);
  });

  it("a link with ?conversation= opens that conversation; an unknown one says so", async () => {
    backend({ "CONV-OPEN": active }, []);
    const { unmount } = renderPage("/banking-agent?conversation=CONV-OPEN");
    expect(await screen.findByText("Pay 500 on my card")).toBeInTheDocument();
    unmount();
    renderPage("/banking-agent?conversation=CONV-GONE");
    expect(await screen.findByText("Conversation not found")).toBeInTheDocument();
    expect(window.localStorage.getItem("agentiq.bankingAgent.conversationId")).toBeNull();
  });

  it("the history opens an ended conversation read-only, and a new conversation keeps the others listed", async () => {
    const calls: string[] = [];
    backend({ "CONV-OPEN": active, "CONV-DONE": ended, "CONV-TEST1": started }, calls);
    renderPage();
    const list = await screen.findByRole("list", { name: "Conversation history" });
    expect(within(list).getAllByRole("button")).toHaveLength(3);
    // Each entry shows what the customer first asked, so similar chats can be told apart.
    expect(within(list).getByRole("button", { name: /CONV-OPEN “Pay 500 on my card” Active/ })).toBeInTheDocument();
    expect(within(list).getByRole("button", { name: /CONV-DONE “Old question” Ended/ })).toBeInTheDocument();
    // A chat with only the greeting was never started; it is not shown as an active conversation.
    expect(within(list).getByRole("button", { name: /CONV-EMPTY Not started/ })).toBeInTheDocument();

    await userEvent.click(within(list).getByText("CONV-DONE"));
    expect(await screen.findByText("Old answer")).toBeInTheDocument();
    expect(screen.getByText(/Conversation ended\./)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Your message" })).not.toBeInTheDocument();
    expect(window.localStorage.getItem("agentiq.bankingAgent.conversationId")).toBe("CONV-DONE");

    await userEvent.click(screen.getByRole("button", { name: "New conversation" }));
    expect(await screen.findByText(/CONV-TEST1/)).toBeInTheDocument();
    expect(calls.filter((c) => c.startsWith("POST"))).toEqual(["POST /api/conversations"]);
    expect(calls.some((c) => c.startsWith("DELETE"))).toBe(false);
    expect(window.localStorage.getItem("agentiq.bankingAgent.conversationId")).toBe("CONV-TEST1");
  });

  it("a reply still in flight when the tab was left is waited for, not invited to be sent twice", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked = { ...started, conversation_id: "CONV-WAIT",
      messages: [...started.messages, { seq: 2, actor: "customer", content: "Any card payments?", created_at: "t" }] };
    const answered = { ...asked, messages: [...asked.messages, { seq: 3, actor: "agent1", content: "None found.", created_at: "t" }] };
    let view: unknown = asked;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/scenarios")) return json(scenarios);
      if (url.includes("/api/conversations?")) return json({ conversations: [] });
      if (url.endsWith("/api/conversations/CONV-WAIT")) return json(view);
      return json({}, 404);
    }));
    renderPage("/banking-agent?conversation=CONV-WAIT");
    expect(await screen.findByText("The assistant is still replying to your last message…")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Your message" })).toBeDisabled();

    view = answered;
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(await screen.findByText("None found.")).toBeInTheDocument();
    expect(screen.queryByText("The assistant is still replying to your last message…")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Your message" })).toBeEnabled();
  });
});
