import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoReset } from "../components/DemoReset";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Demo reset", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("asks first, focuses Cancel, and Cancel or Escape delete nothing", async () => {
    const fetchMock = vi.fn(async () => json({ total: 0, removed: {} }));
    vi.stubGlobal("fetch", fetchMock);
    render(<DemoReset />);
    await userEvent.click(screen.getByRole("button", { name: "Reset demo data…" }));
    const dialog = screen.getByRole("dialog", { name: "Reset demo data?" });
    expect(dialog).toHaveTextContent(/permanently deletes every conversation/);
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await userEvent.keyboard("{Enter}"); // Enter on the focused Cancel closes it
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset demo data…" })).toHaveFocus();

    await userEvent.click(screen.getByRole("button", { name: "Reset demo data…" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends the confirmation word, and shows the server's reason when refused", async () => {
    const fetchMock = vi.fn(async () =>
      json({ detail: { code: "RUNS_ACTIVE", message: "1 test run is still in progress." } }, 409));
    vi.stubGlobal("fetch", fetchMock);
    render(<DemoReset />);
    await userEvent.click(screen.getByRole("button", { name: "Reset demo data…" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete everything and reset" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("1 test run is still in progress.");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/demo/reset");
    expect(JSON.parse(String(init.body))).toEqual({ confirm: "RESET" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled());
  });
});
