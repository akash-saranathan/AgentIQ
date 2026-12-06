import { expect, test } from "@playwright/test";

// Phase 8 gate, in the browser, against the offline backend: a test customer can be saved, reloaded, edited as a
// new version and duplicated. Without a model key the sample is unavailable and the page says so.
test("a test customer is saved, reloaded, edited as version 2 and duplicated", async ({ page }, info) => {
  const name = `E2E cautious payer ${info.project.name} ${Date.now()}`;
  await page.goto("/test-agent-studio");
  await expect(page.getByRole("heading", { level: 1, name: "Test Agent Studio" })).toBeVisible();
  await expect(page.getByText("Customer model: not configured")).toBeVisible();

  await page.getByRole("button", { name: /Cautious payer who checks details/ }).click();
  const form = page.getByRole("form", { name: "Test customer" });
  await form.getByLabel("Name", { exact: true }).fill(name);
  const preview = page.getByRole("complementary", { name: "Customer instructions" });
  await expect(preview).toContainText("Your persona (cautious)");
  await expect(preview).not.toContainText("pending_hold");

  await form.getByRole("button", { name: "Save test customer" }).click();
  await expect(form.getByRole("status")).toContainText("Saved as version 1");

  // Reload from the database through the URL.
  await page.reload();
  await expect(form.getByLabel("Name", { exact: true })).toHaveValue(name);
  await expect(form.getByRole("heading", { name: `${name} · version 1 of 1` })).toBeVisible();

  await form.getByRole("radio", { name: /Impatient/ }).check();
  await form.getByLabel(/Number of runs/).fill("2");
  await form.getByRole("button", { name: "Save as version 2" }).click();
  await expect(form.getByRole("status")).toContainText("Saved as version 2");
  await expect(preview).toContainText("Your persona (impatient)");

  // Version 1 is still there, unchanged.
  await form.getByRole("button", { name: "v1", exact: true }).click();
  await expect(form.getByRole("heading", { name: `${name} · version 1 of 2` })).toBeVisible();
  await expect(form.getByRole("radio", { name: /Cautious/ })).toBeChecked();

  await form.getByRole("button", { name: "Duplicate" }).click();
  await expect(form.getByRole("status")).toContainText(`Duplicated as "Copy of ${name}"`);
  await expect(page.getByRole("button", { name: new RegExp(`^Copy of ${name}`) })).toBeVisible();

  // Invalid input is refused with a reason, before saving.
  await form.getByLabel(/Known facts/).fill("My account is ACC-1001-CHK.");
  await expect(preview.getByRole("alert")).toContainText("remove internal bank identifiers");

  await expect(page.getByRole("button", { name: "Generate a sample first message" })).toHaveCount(0);
  if (info.project.name === "desktop-1440") {
    await form.getByLabel(/Known facts/).fill("Your credit card is the Rewards Card, ending in 0056.");
    await form.getByLabel(/Known facts/).blur();
    await expect(preview).toContainText("- Your credit card is the Rewards Card, ending in 0056.");
    await page.evaluate(() => document.querySelectorAll("*").forEach((el) => { el.scrollTop = 0; }));
    await page.screenshot({ path: "../artifacts/screenshots/phase8-test-agent-studio.png", fullPage: true });
  }
});
