import { expect, test } from "@playwright/test";

// Phase 10 gate, in the browser, against the offline backend and its illustrative pre-production dataset: the page
// answers readiness with reasons, filters change the answer, metric details are reachable, and a failure opens the
// exact conversation's trace.
test("readiness is answered with reasons, filters change it, and a failure opens its trace", async ({ page }, info) => {
  test.setTimeout(90_000);
  await page.goto("/pre-production");
  const readiness = page.getByRole("region", { name: /Readiness of assistant-1.1/ });
  await expect(readiness).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/^Illustrative seeded data: scripted conversations with planted defects/)).toBeVisible();
  await expect(readiness).toContainText("Needs review");
  await expect(readiness).toContainText(/Factual accuracy is 93\.1% \(148 of 159\)/);

  const chart = page.getByRole("list", { name: "Metric pass rates" });
  await expect(chart.getByRole("listitem")).toHaveCount(8);
  const factual = chart.getByRole("listitem").first();
  await factual.hover();
  await expect(factual.getByRole("tooltip")).toContainText("Every balance, charge and amount the assistant states matches the account or transaction it refers to");
  await expect(factual.getByRole("tooltip")).toContainText("Candidate: 93.1%, 148 of 159 passed; 1 N/A not scored.");

  if (info.project.name === "desktop-1440") {
    await page.mouse.move(0, 0);
    // The content area scrolls inside the window, so a tall window shows the whole dashboard in one image.
    await page.setViewportSize({ width: 1440, height: 2000 });
    // The hover above scrolled the content; start the image at the page title.
    await page.locator(".workspace").evaluate((el) => el.scrollTo(0, 0));
    await page.screenshot({ path: "../artifacts/screenshots/phase10-preproduction.png" });
    await page.setViewportSize({ width: 1440, height: 900 });
  }

  await page.getByRole("button", { name: "Show as table" }).click();
  await expect(page.getByRole("table", { name: /Metric pass rates/ }).getByRole("row")).toHaveCount(9);
  await page.getByRole("button", { name: "Show as chart" }).click();

  // Abnormal customers on the candidate breach the hard limit; the baseline has a critical P-001 failure.
  await page.getByLabel("Cohort").selectOption("abnormal");
  await expect(page).toHaveURL(/cohort=abnormal/);
  await expect(readiness).toContainText("Not ready");
  await expect(readiness).toContainText("below the hard limit of 90%");
  await page.getByLabel("Cohort").selectOption("");
  await page.getByLabel("Candidate version").selectOption("assistant-1.0");
  await expect(page.getByRole("region", { name: /Readiness of assistant-1.0/ })).toContainText(
    "1 conversation with a critical failure (P-001");

  // Drill down: the critical failure opens its own trace, which shows the blocked approval.
  const failures = page.getByRole("region", { name: /Top failure reasons/ });
  await failures.getByText("Policy compliance", { exact: true }).click();
  const item = failures.locator(".failure-item").filter({ hasText: "Critical" }).first();
  const caseKey = (await item.locator("strong").first().innerText()).trim();
  expect(caseKey).toMatch(/^PP-\d{4}$/);
  await item.getByRole("link", { name: "Open trace and evaluation" }).click();
  await expect(page).toHaveURL(/\/trace-evaluation\?conversation=CONV-/);
  await expect(page.getByRole("heading", { level: 1, name: "Trace & Evaluation" })).toBeVisible();
  await expect(page.getByText(/blocked/i).first()).toBeVisible({ timeout: 15_000 });
});
