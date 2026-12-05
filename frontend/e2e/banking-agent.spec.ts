import { expect, test } from "@playwright/test";

// Without LLM_API_KEY the backend has no live model. The UI must say so and must not invent a reply.
test("Banking Agent shows the live-model blocker instead of a fake reply", async ({ page }) => {
  await page.goto("/banking-agent");
  await expect(page.getByRole("heading", { level: 1, name: "Banking Agent" })).toBeVisible();
  await expect(page.getByLabel("Customer scenario")).toBeEnabled();

  await page.getByRole("button", { name: "Start conversation" }).click();
  await expect(page.getByRole("alert")).toContainText("live model is not configured");
  await expect(page.getByRole("textbox", { name: "Your message" })).toHaveCount(0);
  await page.screenshot({ path: "../artifacts/screenshots/phase3-banking-agent-blocked.png", fullPage: true });
});
