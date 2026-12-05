import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { TABS } from "../types/tabs";

const healthBody = {
  status: "ok",
  version: "0.1.0",
  database: { reachable: true, schema_version: 1, error: null },
  provider: { configured: false, provider: null, model: null },
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("AgentIQ shell", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const body = url.includes("/api/scenarios") ? { scenarios: [] } : healthBody;
        return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists exactly the seven tabs in the specified order", () => {
    renderAt("/banking-agent");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent?.replace(/^\d+/, "").trim())).toEqual(TABS.map((t) => t.label));
    expect(TABS).toHaveLength(7);
  });

  it("marks the labelled demo source on every screen", () => {
    renderAt("/pre-production");
    expect(screen.getByTestId("source-label")).toHaveTextContent("Demo · Synthetic data");
  });

  it("redirects the root path to the Banking Agent tab", () => {
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1, name: "Banking Agent" })).toBeInTheDocument();
  });

  it("marks placeholder screens explicitly as not implemented, with their phase", () => {
    renderAt("/live-testing");
    expect(screen.getByRole("heading", { level: 1, name: "Live Testing" })).toBeInTheDocument();
    expect(screen.getByText("Not implemented yet")).toBeInTheDocument();
    expect(screen.getByText(/built in Phase 9/)).toBeInTheDocument();
  });

  it("shows the API as ok when /api/health succeeds", async () => {
    renderAt("/banking-agent");
    expect(await screen.findByText("API: ok")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/health", expect.anything());
  });

  it("shows the API as unreachable when /api/health fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    renderAt("/banking-agent");
    await waitFor(() => expect(screen.getByText("API: unreachable")).toBeInTheDocument());
  });

  it("shows a not-found state with a link back for unknown routes", async () => {
    renderAt("/no-such-tab");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Return to the Banking Agent tab" }));
    expect(screen.getByRole("heading", { level: 1, name: "Banking Agent" })).toBeInTheDocument();
  });
});
