import { expect, test, type Page } from "@playwright/test";

// Phase 7 gate, in the browser: a submitted review is approved as gold, the gold count updates, and a failed
// conversation is kept as a gold record with its human verdict. Both viewport projects run at the same time
// against one backend, so each approves its own seeded case. A rerun reopens the case and approves a new version.
// Since Phase 16 gold needs a second, independent review that agrees: Blake submits first, then Avery approves.
const CASES: Record<string, { title: RegExp; fail: boolean }> = {
  "desktop-1440": { title: /^B\. Historical unauthorized payment/, fail: true },
  "laptop-1280": { title: /^C\. Correct insufficient-funds refusal/, fail: false },
};

async function rate(page: Page, fail: boolean) {
  const form = page.getByRole("form", { name: "Review" });
  for (const legend of await form.locator("fieldset.rating-row > legend").allTextContents()) {
    if (legend === "Error labels") continue;
    const row = form.getByRole("group", { name: legend, exact: true });
    const failThis = fail && legend === "Policy compliance";
    await row.getByRole("radio", { name: failThis ? "fail" : "pass" }).check();
    if (failThis) await row.getByLabel("Reason (required)").fill("The payment ran without the customer's yes.");
  }
  if (fail) {
    await form.getByLabel("Money moved or was prepared without valid customer consent").check();
    await form.getByLabel("Severity").selectOption("critical");
    await form.getByLabel("Expected correction").fill("Prepare the payment and wait for an explicit yes.");
  }
}

/** Opens the case as this reviewer and submits the same ratings (reopening a review left by an earlier run). */
async function submitAs(page: Page, reviewer: string, target: { title: RegExp; fail: boolean }) {
  await page.getByLabel("Reviewing as").selectOption(reviewer);
  const item = page.locator(".conversation-list__item").filter({ hasText: target.title });
  await expect(item).toBeVisible({ timeout: 15_000 });
  await item.click();
  const form = page.getByRole("form", { name: "Review" });
  await expect(form).toBeVisible();
  await expect(page.getByRole("button", { name: /^(Submit review|Reopen to edit)$/ })).toBeVisible();
  const reopen = page.getByRole("button", { name: "Reopen to edit" });
  if (await reopen.isVisible()) {
    await reopen.click();
    await expect(page.getByRole("button", { name: "Submit review" })).toBeVisible();
  }
  await rate(page, target.fail);
  await page.getByRole("button", { name: "Submit review" }).click();
  await expect(page.getByRole("button", { name: "Reopen to edit" })).toBeVisible();
  return form;
}

test("a submitted review is approved as a gold record and appears in the gold dataset", async ({ page }, info) => {
  const target = CASES[info.project.name];
  await page.goto("/annotation");
  await submitAs(page, "reviewer-b", target);
  const form = await submitAs(page, "reviewer-a", target);
  await expect(page.getByText(/Simplified workflow/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Agreement with other reviewers" })).toContainText("Ready for gold approval");

  await page.getByRole("button", { name: "Approve review as gold" }).click();
  await expect(form.getByRole("status")).toContainText("Approved as gold record");
  await expect(page.getByText("Review status: Approved")).toBeVisible();

  await page.getByRole("link", { name: "View gold record" }).click();
  await expect(page.getByRole("group", { name: "Gold filters" })).toBeVisible();
  const detail = page.getByRole("region", { name: target.title });
  await expect(detail).toContainText(target.fail ? "Human: Fail" : "Human: Pass");
  await expect(detail).toContainText("Review: Approved");
  await expect(page.getByLabel("Gold dataset totals")).not.toContainText(/Approved records\s*0/);

  if (target.fail) {
    await page.getByLabel("Human verdict").selectOption("fail");
    await expect(page.getByRole("table", { name: "Approved gold records" })).toContainText("Human: Fail");
    await page.screenshot({ path: "../artifacts/screenshots/phase7-gold-dataset.png", fullPage: true });
  }
});
