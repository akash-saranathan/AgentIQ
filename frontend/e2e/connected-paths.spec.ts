import { expect, test, type Page } from "@playwright/test";

// Phase 12 gate, in the browser, against the offline backend: the tabs are joined up. Each path follows the links a
// user would click, and fails on any console error or failed request along the way. Live-model paths (a Tab 1
// chat, a live run reaching the executed-runs dashboard) need a model key; they are covered by API tests offline.

function watchErrors(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") problems.push(`console: ${m.text()}`); });
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("response", (r) => { if (r.status() >= 400) problems.push(`http ${r.status()} ${r.url()}`); });
  return problems;
}

test("historical flawed trace: tagged in Tab 2, evaluated as a critical failure, opened for review in Tab 3", async ({ page }) => {
  const problems = watchErrors(page);
  await page.goto("/annotation"); // seeds the review cases on a new database
  await expect(page.locator(".conversation-list__item").first()).toBeVisible({ timeout: 15_000 });

  await page.goto("/trace-evaluation");
  await expect(page.getByTestId("source-label")).toContainText("each tagged");
  const item = page.locator(".conv-card").filter({ hasText: "Historical flawed trace" }).first();
  await expect(item).toContainText("Card payment");
  await item.click();
  await expect(page).toHaveURL(/conversation=CONV-/);
  await expect(page.locator(".provenance-line")).toContainText("Imported historical trace, kept as a known failure");

  // The other viewport project may already have evaluated this shared case; either button runs it.
  await page.getByRole("button", { name: /^Evaluate (conversation|again)$/ }).click();
  await expect(page.getByText(/Critical policy failure: money moved without valid customer consent/)).toBeVisible({ timeout: 15_000 });
  await expect(page.locator(".eval-side .verdict-card .status-pill").filter({ hasText: /^FAIL$/ }).first()).toBeVisible();

  await page.getByRole("link", { name: "Review in Annotation" }).click();
  await expect(page).toHaveURL(/\/annotation\?case=CONV-/);
  await expect(page.getByRole("heading", { level: 2, name: /^B\. Historical unauthorized payment/ })).toBeVisible();
  await expect(page.locator(".provenance-line")).toContainText("Historical flawed trace");
  await expect(page.getByRole("form", { name: "Review" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("a test customer's offline run reaches its trace and evaluation; offline replays stay off the dashboard", async ({ page }, info) => {
  test.setTimeout(120_000);
  const problems = watchErrors(page);
  const options = await (await page.request.get("/api/test-agents/options")).json();
  const preset = options.presets.find((p: { preset_id: string }) => p.preset_id === "cooperative-payment").config;
  const config = await (await page.request.post("/api/test-agents",
    { data: { ...preset, name: `E2E path ${info.project.name} ${Date.now()}`, runs: 1 } })).json();

  await page.goto(`/live-testing?config=${config.config_id}&version=1`);
  const setup = page.getByRole("form", { name: "Run setup" });
  await expect(setup.getByRole("radio", { name: /Offline replay/ })).toBeChecked();
  await setup.getByRole("button", { name: "Start run" }).click();
  const result = page.getByRole("status").filter({ hasText: /Completed|Stopped|Failed/ });
  await expect(result).toContainText("Completed", { timeout: 60_000 });

  await result.getByRole("link", { name: "Open trace and evaluation" }).click();
  await expect(page.locator(".provenance-line")).toContainText("Offline replay run");
  await expect(page.locator(".provenance-line")).toContainText("Test run replayed offline from a fixed script");
  // The run was evaluated when it finished: the panel shows that stored record without a new click.
  await expect(page.locator(".eval-side .verdict-card .status-pill").filter({ hasText: /^(PASS|FAIL|INCOMPLETE)$/ }).first())
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Review in Annotation" })).toBeVisible();

  await page.goto("/pre-production?source=executed");
  await expect(page.getByTestId("source-label")).toHaveText("Executed test runs from Live Testing (live model)", { timeout: 60_000 });
  expect(problems).toEqual([]);
});

test("a production alert's failure opens its trace, and from there its review", async ({ page }) => {
  test.setTimeout(120_000);
  const problems = watchErrors(page);
  await page.goto("/production-monitoring");
  const alerts = page.getByRole("region", { name: /Alerts and investigation/ });
  await expect(alerts).toBeVisible({ timeout: 60_000 });
  const factual = alerts.locator(".alert-item").filter({ hasText: "Factual accuracy: hard breach" });
  await factual.getByRole("button", { name: "Show the failures" }).click();
  const list = page.getByRole("list", { name: "Failures behind: Factual accuracy: hard breach" });
  await list.getByRole("link", { name: "Open trace and evaluation" }).first().click();

  await expect(page.locator(".provenance-line")).toContainText("Illustrative seeded simulated production dataset");
  await page.getByRole("link", { name: "Review in Annotation" }).click();
  await expect(page).toHaveURL(/\/annotation\?case=CONV-/);
  await expect(page.locator(".provenance-line")).toContainText("Illustrative seeded");
  await expect(page.getByRole("form", { name: "Review" })).toBeVisible();
  expect(problems).toEqual([]);
});
