import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { AppShell } from "../components/AppShell";

function ShowLocation() {
  const location = useLocation();
  return <p data-testid="location">{location.pathname + location.search}</p>;
}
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
    window.sessionStorage.clear();
  });

  it("sidebar links return to where each tab was left, so a chosen conversation stays (BUG-003); Live Testing opens clean", async () => {
    const shell = (path: string) => render(
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="*" element={<ShowLocation />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    const first = shell("/trace-evaluation?conversation=CONV-1");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    await userEvent.click(within(nav).getByRole("link", { name: /Live Testing/ }));
    expect(screen.getByTestId("location")).toHaveTextContent("/live-testing");
    expect(within(nav).getByRole("link", { name: /Trace & Evaluation/ })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-1");
    expect(within(nav).getByRole("link", { name: /Pre-production/ })).toHaveAttribute("href", "/pre-production");
    await userEvent.click(within(nav).getByRole("link", { name: /Trace & Evaluation/ }));
    expect(screen.getByTestId("location")).toHaveTextContent("/trace-evaluation?conversation=CONV-1");
    first.unmount();

    // Live Testing never reopens an earlier run: its link stays plain even after a run was shown there.
    const second = shell("/live-testing?batch=BATCH-1&run=RUN-1");
    const navLive = screen.getByRole("navigation", { name: "Primary" });
    await userEvent.click(within(navLive).getByRole("link", { name: /Pre-production/ }));
    expect(within(navLive).getByRole("link", { name: /Live Testing/ })).toHaveAttribute("href", "/live-testing");
    second.unmount();

    // A reload in this browser tab keeps the memory; a stored value can only ever be a query string.
    window.sessionStorage.setItem("agentiq.tabLocations", JSON.stringify({ "/annotation": "//evil.example",
      "/trace-evaluation": "?conversation=CONV-2", "/live-testing": "?run=RUN-2" }));
    shell("/banking-agent");
    const nav2 = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav2).getByRole("link", { name: /Annotation & Gold/ })).toHaveAttribute("href", "/annotation");
    expect(within(nav2).getByRole("link", { name: /Trace & Evaluation/ })).toHaveAttribute("href", "/trace-evaluation?conversation=CONV-2");
    expect(within(nav2).getByRole("link", { name: /Live Testing/ })).toHaveAttribute("href", "/live-testing");
  });

  it("lists exactly the eight tabs in the specified order, Annotation Consistency right after Annotation & Gold", () => {
    renderAt("/banking-agent");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent?.replace(/^\d+/, "").trim())).toEqual(TABS.map((t) => t.label));
    expect(TABS).toHaveLength(8);
    expect(TABS.map((t) => t.label).slice(2, 4)).toEqual(["Annotation & Gold", "Annotation Consistency"]);
  });

  it("shows the data source label on both dashboards at once, before their data arrives", () => {
    for (const [path, text] of [["/pre-production", /^Illustrative seeded data/], ["/production-monitoring", /^Simulated production: illustrative seeded records.*not live traffic$/]] as const) {
      const { unmount } = renderAt(path);
      expect(screen.getByTestId("source-label")).toHaveTextContent(text);
      unmount();
    }
  });

  it("redirects the root path to the Banking Agent tab", () => {
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1, name: "Banking Agent" })).toBeInTheDocument();
  });

  it("has no placeholder screens left: every tab renders its own page", () => {
    for (const tab of TABS) {
      const { unmount } = renderAt(tab.path);
      expect(screen.getByRole("heading", { level: 1, name: tab.label })).toBeInTheDocument();
      expect(screen.queryByText("Not implemented yet")).not.toBeInTheDocument();
      unmount();
    }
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

  it("switches the whole window between light and dark, and Auto follows the system setting", async () => {
    renderAt("/banking-agent");
    const themes = screen.getByRole("group", { name: "Colour theme" });
    expect(within(themes).getByRole("button", { name: "Auto" })).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.dataset.theme).toBeUndefined();

    await userEvent.click(within(themes).getByRole("button", { name: "Dark" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("agentiq.theme")).toBe("dark");
    expect(within(themes).getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(within(themes).getByRole("button", { name: "Light" }));
    expect(document.documentElement.dataset.theme).toBe("light");

    await userEvent.click(within(themes).getByRole("button", { name: "Auto" }));
    expect(document.documentElement.dataset.theme).toBeUndefined();
    expect(window.localStorage.getItem("agentiq.theme")).toBeNull();
  });
});
