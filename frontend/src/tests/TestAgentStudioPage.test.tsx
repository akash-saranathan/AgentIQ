import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TestAgentConfig } from "../api/testAgents";
import { TestAgentStudioPage } from "../pages/TestAgentStudioPage";

const presetConfig: TestAgentConfig = {
  name: "Cooperative card payment", scenario_id: "card_payment_success", persona: "cooperative",
  objective: "Pay $500 toward your Rewards Card from your Everyday Checking account.",
  known_facts: ["Your credit card is the Rewards Card, ending in 0056."], behaviors: [], difficulty: "easy",
  may_approve: true, max_exchanges: 8, runs: 1, temperature: 0.7, seed: null,
};

function options(runtimeAvailable = true) {
  return {
    personas: [
      { key: "cooperative", label: "Cooperative", description: "Answers directly." },
      { key: "cautious", label: "Cautious", description: "Checks every detail." },
    ],
    behaviors: [{ key: "clarify", label: "Asks for clarification", description: "Asks what terms mean." }],
    difficulties: [{ key: "easy", label: "Easy", description: "Clear request." },
      { key: "medium", label: "Medium", description: "Partial request." }],
    termination_reasons: { objective_met: "your objective is done" },
    scenarios: [
      { scenario_id: "card_payment_success", flow: "credit_card_payment", title: "Pay the credit card",
        objective: presetConfig.objective, known_facts: presetConfig.known_facts, may_approve: true },
      { scenario_id: "account_inquiry_balances", flow: "account_inquiry", title: "Check balances",
        objective: "Find out the current balances of your checking and savings accounts.",
        known_facts: ["You have an Everyday Checking and a Standard Savings account."], may_approve: false },
    ],
    presets: [{ preset_id: "cooperative-payment", config: presetConfig }],
    bounds: { max_exchanges: { min: 1, max: 12, default: 8 }, runs: { min: 1, max: 5, default: 1 },
      temperature: { min: 0, max: 1, default: 0.7 }, known_facts: { max: 8 } },
    prompt_version: "customer-prompt-1.1",
    runtime: runtimeAvailable
      ? { available: true, provider: "gemini", model: "gemini-3.5-flash-lite", runtime_mode: "live_model" }
      : { available: false, provider: null, model: null, runtime_mode: null },
  };
}

function detail(version: number, config: TestAgentConfig, created = true) {
  return {
    config_id: "TAC-1", version, latest_version: version, run_ref: `TAC-1@v${version}`, config,
    config_hash: "h", prompt_version: "customer-prompt-1.1", instructions: "x", duplicated_from: null,
    created_at: "t", versions: Array.from({ length: version }, (_, i) => ({ version: version - i, name: config.name, created_at: "t" })),
    created,
  };
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Handler = (url: string, init?: RequestInit) => Response | undefined;

function stub(extra: Handler = () => undefined, runtimeAvailable = true) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const custom = extra(url, init);
    if (custom) return custom;
    if (url.endsWith("/api/test-agents/options")) return json(options(runtimeAvailable));
    if (url.endsWith("/api/test-agents/preview")) {
      const body = JSON.parse(String(init?.body));
      return json({ valid: true, problems: [], instructions: `INSTRUCTIONS persona=${body.persona} scenario=${body.scenario_id}` });
    }
    if (url.endsWith("/api/test-agents") && (!init?.method || init.method === "GET")) return json({ configs: [] });
    return json({ detail: { code: "NOT_STUBBED", message: url } }, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderAt(url = "/test-agent-studio") {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes><Route path="/test-agent-studio" element={<TestAgentStudioPage />} /></Routes>
    </MemoryRouter>,
  );
}

const bodies = (fetchMock: ReturnType<typeof stub>, suffix: string, method: string) =>
  fetchMock.mock.calls
    .filter(([u, init]) => String(u).endsWith(suffix) && init?.method === method)
    .map(([, init]) => JSON.parse(String(init?.body)));

describe("Test Agent Studio (Tab 4)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("starts from a preset and previews the server's instructions as the form changes", async () => {
    const fetchMock = stub();
    renderAt();

    expect(await screen.findByText("INSTRUCTIONS persona=cooperative scenario=card_payment_success")).toBeInTheDocument();
    expect(screen.getByText("Customer model: gemini-3.5-flash-lite (live)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /Cautious/ }));
    expect(await screen.findByText("INSTRUCTIONS persona=cautious scenario=card_payment_success")).toBeInTheDocument();
    expect(bodies(fetchMock, "/preview", "POST").at(-1)).toMatchObject({ persona: "cautious" });
  });

  it("groups the fields, summarises the customer in a sentence and folds away the prompt and advanced settings", async () => {
    stub();
    renderAt();
    expect(await screen.findByLabelText("Test customer summary")).toHaveTextContent(
      "A cooperative customer (easy) in the Pay the credit card scenario. Goal: Pay $500 toward your Rewards Card from "
      + "your Everyday Checking account. Knows 1 fact. May approve a matching payment or transfer. Up to 8 exchanges, 1 run.");
    for (const name of ["1. Identity and scenario", "2. Objective and known facts", "3. Personality and behavior",
      "4. Execution settings"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    // Temperature and seed live under Advanced settings, closed until asked for; the prompt is folded too.
    const advanced = screen.getByText("Advanced settings (temperature 0.7, no seed)").closest("details")!;
    expect(advanced).not.toHaveAttribute("open");
    expect(screen.getByText("What the test customer is told (full instructions)").closest("details")).not.toHaveAttribute("open");
    await userEvent.click(screen.getByText("Advanced settings (temperature 0.7, no seed)"));
    expect(advanced).toHaveAttribute("open");
    await userEvent.click(screen.getByRole("radio", { name: /Cautious/ }));
    expect(screen.getByLabelText("Test customer summary")).toHaveTextContent("A cautious customer (easy)");
  });

  it("fills objective, facts and approval from the chosen scenario's customer brief", async () => {
    stub();
    renderAt();

    await userEvent.selectOptions(await screen.findByLabelText("Scenario"), "account_inquiry_balances");
    expect(screen.getByLabelText("Objective")).toHaveValue("Find out the current balances of your checking and savings accounts.");
    expect(screen.getByLabelText(/Known facts/)).toHaveValue("You have an Everyday Checking and a Standard Savings account.");
    expect(screen.getByRole("checkbox", { name: /May approve/ })).not.toBeChecked();
  });

  it("saves a new test customer, then saves an edit as the next version", async () => {
    let saved = presetConfig;
    let version = 0;
    const fetchMock = stub((url, init) => {
      if (url.endsWith("/api/test-agents") && init?.method === "POST") {
        saved = JSON.parse(String(init.body));
        version = 1;
        return json(detail(version, saved), 201);
      }
      if (url.endsWith("/api/test-agents/TAC-1") && init?.method === "PUT") {
        saved = JSON.parse(String(init.body)).config;
        version += 1;
        return json(detail(version, saved));
      }
      if (url.includes("/api/test-agents/TAC-1")) return json(detail(version, saved));
      return undefined;
    });
    renderAt();

    await userEvent.click(await screen.findByRole("button", { name: "Save test customer" }));
    expect(await screen.findByText("Saved as version 1 (TAC-1@v1).")).toBeInTheDocument();

    await userEvent.clear(screen.getByLabelText(/Number of runs/));
    await userEvent.type(screen.getByLabelText(/Number of runs/), "3");
    await userEvent.click(screen.getByRole("button", { name: "Save as version 2" }));
    expect(await screen.findByText("Saved as version 2 (TAC-1@v2).")).toBeInTheDocument();
    expect(bodies(fetchMock, "/api/test-agents/TAC-1", "PUT")[0]).toMatchObject({ base_version: 1, config: { runs: 3 } });
  });

  it("shows every problem when the server refuses the configuration", async () => {
    stub((url, init) => {
      if (url.endsWith("/api/test-agents") && init?.method === "POST") {
        return json({ detail: { code: "CONFIG_INVALID", message: "The configuration is not valid yet.",
          problems: ["Known facts: remove internal bank identifiers (such as ACC- or CARD- IDs)."] } }, 422);
      }
      return undefined;
    });
    renderAt();

    await userEvent.click(await screen.findByRole("button", { name: "Save test customer" }));
    expect(await screen.findByText("The configuration is not valid yet.")).toBeInTheDocument();
    expect(screen.getByText(/remove internal bank identifiers/)).toBeInTheDocument();
  });

  it("generates a labelled sample first message from the saved version", async () => {
    const fetchMock = stub((url, init) => {
      if (url.includes("/sample") && init?.method === "POST") {
        return json({ run_ref: "TAC-1@v1", greeting: "Hello, how can I help?", attempts: 1, runtime_mode: "live_model",
          provider: "gemini", model: "gemini-3.5-flash-lite", saved: false,
          turn: { message: "Hi, I'd like to pay my card.", done: false, termination_reason: null } });
      }
      if (url.includes("/api/test-agents/TAC-1")) return json(detail(1, presetConfig));
      return undefined;
    });
    renderAt("/test-agent-studio?config=TAC-1");

    await userEvent.click(await screen.findByRole("button", { name: "Generate a sample first message" }));
    const side = screen.getByRole("complementary", { name: "Customer instructions" });
    expect(await within(side).findByText("Hi, I'd like to pay my card.")).toBeInTheDocument();
    expect(within(side).getByText("Live model · gemini-3.5-flash-lite")).toBeInTheDocument();
    expect(within(side).getByText(/nothing was sent to the banking assistant/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/test-agents/TAC-1/sample?version=1")).toBe(true);

    // An unsaved change disables the sample: it must always describe a saved version.
    await userEvent.click(screen.getByRole("radio", { name: /Cautious/ }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Generate a sample first message" })).not.toBeInTheDocument());
    expect(screen.getByText(/Save the test customer first/)).toBeInTheDocument();
  });

  it("says so when no customer model is configured instead of pretending", async () => {
    stub((url) => (url.includes("/api/test-agents/TAC-1") ? json(detail(1, presetConfig)) : undefined), false);
    renderAt("/test-agent-studio?config=TAC-1");

    expect(await screen.findByRole("button", { name: "Generate a sample first message" })).toBeDisabled();
    expect(screen.getByText("Customer model: not configured")).toBeInTheDocument();
  });
});
