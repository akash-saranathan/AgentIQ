import { expect, test } from "@playwright/test";

// Without LLM_API_KEY the backend has no live model. The UI must say so up front, before any click, and must not
// invent a reply (Phase 12: the blocker shows at once instead of after a failed start; the API refuses as well).
test("Banking Agent shows the live-model blocker instead of a fake reply", async ({ page }) => {
  await page.goto("/banking-agent");
  await expect(page.getByRole("heading", { level: 1, name: "Banking Agent" })).toBeVisible();
  await expect(page.getByLabel("Customer scenario")).toBeEnabled();

  await expect(page.getByTestId("source-label")).toHaveText("Live model: not configured");
  await expect(page.getByRole("heading", { name: "No live model configured" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start conversation" })).toBeDisabled();
  await expect(page.getByText("Chat needs a live model. The other tabs work without one.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Your message" })).toHaveCount(0);
  await page.screenshot({ path: "../artifacts/screenshots/phase3-banking-agent-blocked.png", fullPage: true });
});
