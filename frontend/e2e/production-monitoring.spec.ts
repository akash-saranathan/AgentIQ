import { expect, test } from "@playwright/test";

// Phase 11 gate, in the browser, against the offline backend and its simulated production dataset: the page shows
// what deteriorated, when, how badly, where and what to do next; filters recompute it; an alert opens the exact
// conversations behind it; and the simulation label never leaves the page.
test("deterioration is shown with when, where and next steps, and an alert opens its conversations", async ({ page }, info) => {
  test.setTimeout(90_000);
  await page.goto("/production-monitoring");
  const alerts = page.getByRole("region", { name: /Alerts and investigation/ });
  await expect(alerts).toBeVisible({ timeout: 60_000 });
  const label = page.getByTestId("source-label");
  await expect(label).toHaveText(/^Simulated production: illustrative seeded records.*not live traffic$/);

  // What, how badly, when, where, next step.
  const items = alerts.locator(".alert-item");
  await expect(items.first()).toContainText("P-001 critical incident");
  const factual = items.filter({ hasText: "Factual accuracy: hard breach" });
  await expect(factual).toContainText(/87\.8% \(86 of 98\) in the last 7 days, against 98\.8% in the baseline \(−11\.0 pp\)/);
  await expect(factual).toContainText("When: Below the healthy level of 95% since 2026-11-24; below the hard limit of 90% since 2026-12-04.");
  await expect(factual).toContainText("Where: 10 of 12 failures are in Transaction dispute with abnormal customers.");
  await expect(factual).toContainText("Nothing is rolled back automatically.");
  await expect(page.getByText(/Customer mix changed: abnormal customers were 25\.0% of conversations in the baseline and 50\.0% now/)).toBeVisible();

  // The chart reads out each day by keyboard.
  const chart = page.getByRole("group", { name: /Factual accuracy, 7-day rolling pass rate from Nov 6 to Dec 5/ });
  await chart.focus();
  await expect(page.locator(".ts-tip")).toContainText("Dec 5");
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expect(page.locator(".ts-tip")).toContainText("Dec 2");
  await expect(page.locator(".ts-tip")).toContainText("10 evaluations incomplete that day");
  await page.keyboard.press("ArrowLeft");
  await expect(page.locator(".ts-tip")).toContainText("1 critical incident");

  if (info.project.name === "desktop-1440") {
    // Hover the incident day so the screenshot shows the tooltip; the window is tall enough for the whole page.
    await page.setViewportSize({ width: 1440, height: 1900 });
    await chart.blur();
    await page.evaluate(() => document.querySelectorAll("*").forEach((el) => { if (el.scrollTop) el.scrollTop = 0; }));
    const box = (await chart.boundingBox())!;
    await page.mouse.move(box.x + box.width * 0.76, box.y + box.height * 0.5);
    await page.screenshot({ path: "../artifacts/screenshots/phase11-production-monitoring.png" });
    await page.mouse.move(0, 0);
    await page.setViewportSize({ width: 1440, height: 900 });
  }

  // Filters recompute without moving the windows; the label stays.
  await page.getByRole("group", { name: "Monitoring filters" }).getByLabel("Cohort").selectOption("normal");
  await expect(page).toHaveURL(/cohort=normal/);
  await expect(alerts.locator(".alert-item").filter({ hasText: "Factual accuracy: hard breach" })).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2, name: /vs current Nov 29–Dec 5/ })).toBeVisible();
  await expect(label).toContainText("not live traffic");
  await page.getByRole("button", { name: "Reset filters" }).click();

  // Drill down: the alert lists its 12 failures, and one opens its own trace.
  await factual.getByRole("button", { name: "Show the failures" }).click();
  const list = page.getByRole("list", { name: "Failures behind: Factual accuracy: hard breach" });
  await expect(list.locator(".failure-item")).toHaveCount(12);
  await expect(list.locator(".failure-item").first()).toContainText(/SP-\d{4}/);
  await list.getByRole("link", { name: "Open trace and evaluation" }).first().click();
  await expect(page).toHaveURL(/\/trace-evaluation\?conversation=CONV-/);
  await expect(page.getByRole("heading", { level: 1, name: "Trace & Evaluation" })).toBeVisible();
  await expect(page.getByText(/simulated production dataset SP-\d{4}/).first()).toBeVisible({ timeout: 15_000 });
});
