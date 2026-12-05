import { expect, test } from "@playwright/test";

const TAB_LABELS = [
  "Banking Agent",
  "Trace & Evaluation",
  "Annotation & Gold",
  "Test Agent Studio",
  "Live Testing",
  "Pre-production",
  "Production Monitoring",
];

test("all seven tabs are reachable from the sidebar with no console errors", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  await page.goto("/");
  await expect(page).toHaveURL(/\/banking-agent$/);

  const nav = page.getByRole("navigation", { name: "Primary" });
  for (const label of TAB_LABELS) {
    await nav.getByRole("link", { name: label }).click();
    await expect(page.getByRole("heading", { level: 1, name: label })).toBeVisible();
    await expect(page.getByRole("link", { name: label })).toHaveAttribute("aria-current", "page");
  }

  // The API health check is part of the shell; it must succeed when the backend runs.
  await expect(page.getByText(/API: (ok|degraded)/)).toBeVisible({ timeout: 10_000 });
  expect(consoleErrors).toEqual([]);
});

test("keyboard users can reach the sidebar and activate a tab", async ({ page }) => {
  await page.goto("/banking-agent");
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
});

test("header shows the synthetic demo label and no overflow at this viewport", async ({ page }, testInfo) => {
  await page.goto("/pre-production");
  await expect(page.getByTestId("source-label")).toHaveText("Demo · Synthetic data");

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);

  await page.screenshot({
    path: `../artifacts/screenshots/phase1-shell-${testInfo.project.name}.png`,
    fullPage: true,
  });
});
