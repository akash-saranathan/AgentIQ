import { expect, test } from "@playwright/test";

// Phase 9 gate, in the browser, against the offline backend: a saved test customer is chosen by version, a batch of
// two offline-replay runs is started, the conversation streams in as two agents with tool steps, both runs finish
// and are evaluated, and the run links to its trace and to Annotation. Without a model key, live mode is disabled.
test("a batch of two offline runs streams, finishes, is evaluated and links to its trace", async ({ page }, info) => {
  test.setTimeout(120_000);
  const options = await (await page.request.get("/api/test-agents/options")).json();
  const preset = options.presets.find((p: { preset_id: string }) => p.preset_id === "cooperative-payment").config;
  const name = `E2E live ${info.project.name} ${Date.now()}`;
  const created = await (await page.request.post("/api/test-agents", { data: { ...preset, name, runs: 2 } })).json();

  await page.goto(`/live-testing?config=${created.config_id}&version=1`);
  await expect(page.getByRole("heading", { level: 1, name: "Live Testing" })).toBeVisible();
  const setup = page.getByRole("form", { name: "Run setup" });
  await expect(setup.getByLabel("Test customer")).toHaveValue(created.config_id);
  await expect(setup.getByLabel("Version")).toHaveValue("1");
  await expect(setup.getByRole("radio", { name: /Live model \(not configured\)/ })).toBeDisabled();
  await expect(setup.getByRole("radio", { name: /Offline replay/ })).toBeChecked();
  await expect(setup.getByLabel(/Number of runs/)).toHaveValue("2");

  await setup.getByRole("button", { name: "Start 2 runs" }).click();
  await expect(page).toHaveURL(/batch=BATCH-.*run=RUN-|run=RUN-.*batch=BATCH-/);
  const runView = page.getByRole("region", { name: new RegExp(`${name} · run 1`) });
  await expect(runView.getByText("Offline replay: scripted messages, not a live conversation")).toBeVisible();

  const log = runView.getByRole("log", { name: "Conversation" });
  await expect(log.getByText("Test customer").first()).toBeVisible({ timeout: 30_000 });
  await expect(log.getByText("Banking assistant").first()).toBeVisible();
  await expect(log.locator(".live-run__tool").first()).toBeVisible();

  const result = runView.getByRole("status").filter({ hasText: /Completed|Stopped|Failed/ });
  await expect(result).toContainText("Completed", { timeout: 60_000 });
  await expect(result).toContainText("Evaluation:");

  const batch = page.getByRole("region", { name: "Batch progress" });
  await expect(batch).toContainText("2 of 2", { timeout: 60_000 });
  await expect(batch.getByRole("progressbar", { name: "Runs finished" })).toHaveAttribute("value", "2");

  // Reload: the run is rebuilt from stored events, nothing is lost or doubled.
  const before = await log.locator(".chat-bubble").count();
  await page.reload();
  await expect(result).toContainText("Completed");
  await expect(log.locator(".chat-bubble")).toHaveCount(before);
  await expect(setup.getByLabel("Test customer")).toHaveValue(created.config_id); // the URL kept the choice
  await expect(setup.getByLabel("Version")).toHaveValue("1");

  if (info.project.name === "desktop-1440") {
    await page.evaluate(() => document.querySelectorAll("*").forEach((el) => { el.scrollTop = 0; }));
    await page.screenshot({ path: "../artifacts/screenshots/phase9-live-testing.png", fullPage: true });
  }

  await expect(result.getByRole("link", { name: "Review in Annotation" })).toHaveAttribute("href", /\/annotation\?case=CONV-/);
  await result.getByRole("link", { name: "Open trace and evaluation" }).click();
  await expect(page).toHaveURL(/\/trace-evaluation\?conversation=CONV-/);
  await expect(page.getByRole("heading", { level: 1, name: "Trace & Evaluation" })).toBeVisible();
});
