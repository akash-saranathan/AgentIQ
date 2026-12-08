import { expect, test } from "@playwright/test";

// Phase 16, in the browser: the demonstration reviews go through the real consistency pipeline, a Pass vs Fail
// disagreement is shown side by side, and a person resolves it with a reason. Both viewport projects share one
// backend, so only desktop-1440 records a resolution; a rerun finds the group already resolved.

test("the demonstration groups show a disagreement side by side, and a person resolves it", async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.goto("/annotation-consistency");
  await expect(page.getByRole("heading", { level: 1, name: "Annotation Consistency" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Three different checks" })).toContainText("Evaluator calibration");

  await page.getByRole("button", { name: "Add the four demonstration groups" }).click();
  await expect(page.getByRole("region", { name: "Consistency check" }).getByRole("status")).toContainText("Check run:", { timeout: 60_000 });

  // Same conversation, Avery Pass vs Blake Fail on factual accuracy.
  await page.getByRole("button", { name: /^All \(/ }).click();
  const row = page.getByRole("row").filter({ hasText: "Factual accuracy" }).filter({ hasText: /Human review required|Resolved/ }).first();
  await expect(row).toBeVisible();
  await row.getByRole("button").click();
  await expect(page).toHaveURL(/group=CG-/);

  const glance = page.getByLabel("Comparison at a glance");
  await expect(glance).toContainText("Avery Chen");
  await expect(glance).toContainText("Blake Morgan");
  await expect(glance).toContainText("Same conversation");
  await expect(page.getByRole("article", { name: "Avery Chen (fictional)'s review" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Blake Morgan (fictional)'s review" })).toBeVisible();

  if (info.project.name === "desktop-1440" && await page.getByRole("button", { name: "Record resolution and recheck" }).isVisible()) {
    await expect(glance).toContainText("Annotation consistency: 50.0%");
    await expect(page.getByText(/The agent does not decide which reviewer is correct/)).toBeVisible();
    await page.getByLabel("Acting as").selectOption("reviewer-c");
    await page.getByRole("combobox", { name: /^Agreed rating/ }).selectOption("pass");
    await page.getByLabel(/^Resolution reason/).fill("The stated balance matches the get_balance tool result.");
    await page.getByRole("button", { name: "Record resolution and recheck" }).click();
    await expect(page.getByRole("status").filter({ hasText: "recorded" })).toContainText("Resolved", { timeout: 30_000 });
  }
  if (info.project.name === "desktop-1440") {
    await expect(glance).toContainText("Status: Resolved");
    await expect(page.getByText("Resolution history")).toBeVisible();
  }

  // Offline there is no AI model: similar-conversation groups are Unavailable and show no score.
  await page.getByRole("button", { name: /^Unavailable \(/ }).click();
  const unavailable = page.getByRole("table").getByRole("row").nth(1);
  await expect(unavailable).toContainText("Similar conversations");
  await expect(unavailable).toContainText("Unavailable");
});
