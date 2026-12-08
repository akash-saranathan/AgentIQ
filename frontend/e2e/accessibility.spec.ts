import { expect, test, type Page } from "@playwright/test";

// Phase 1 accessibility checks: keyboard-only navigation and labelled form controls.
// Runs offline: the backend needs no model key (the review page seeds its cases without one).

/** Presses Tab until the element matching `isTarget` is focused, or gives up after `max` presses. */
async function tabUntil(page: Page, isTarget: () => boolean, max = 25): Promise<boolean> {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    if (await page.evaluate(isTarget)) return true;
  }
  return false;
}

test("keyboard only: Tab reaches every sidebar tab in order, Enter opens it, focus is visible", async ({ page }) => {
  await page.goto("/banking-agent");

  // The skip link is the first stop, and it is visible when focused.
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();

  // Each tab link is reachable with Tab, in sidebar order, and shows a visible focus outline.
  const labels = await page.getByRole("navigation", { name: "Primary" }).getByRole("link").allInnerTexts();
  expect(labels).toHaveLength(8);
  for (const raw of labels) {
    const name = raw.replace(/^\d+\s*/, "").trim();
    const reached = await tabUntil(page, () =>
      document.activeElement?.closest("nav[aria-label='Primary']") !== null &&
      document.activeElement?.getAttribute("href") !== null &&
      (document.activeElement as HTMLElement).dataset.checked !== "yes");
    expect(reached, `Tab should reach "${name}"`).toBe(true);
    const focused = page.locator(":focus");
    await expect(focused).toContainText(name);
    const outline = await focused.evaluate((el) => {
      (el as HTMLElement).dataset.checked = "yes";
      const style = getComputedStyle(el);
      return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
    });
    expect(outline.style, `"${name}" needs a visible focus outline`).not.toBe("none");
    expect(outline.width).toBeGreaterThan(0);
  }

  // Enter on a focused tab opens it, without a mouse.
  await page.goto("/banking-agent");
  // Match the focused link itself: before the first Tab lands, the focused element is the body, whose text includes every tab name.
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const reached = await tabUntil(page, () =>
    (document.activeElement?.closest("nav[aria-label='Primary'] a")?.textContent ?? "").includes("Annotation & Gold"));
  expect(reached).toBe(true);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/annotation/);
  await expect(page.getByRole("heading", { level: 1, name: "Annotation & Gold" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Annotation & Gold" })).toHaveAttribute("aria-current", "page");
});

/** Returns a description of every visible form control on the page that has no accessible name. */
async function unlabelledControls(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const controls = Array.from(document.querySelectorAll<HTMLElement>("input, select, textarea, button"));
    const visible = controls.filter((el) => el.offsetParent !== null && (el as HTMLInputElement).type !== "hidden");
    const hasName = (el: HTMLElement): boolean => {
      if (el.getAttribute("aria-label")?.trim()) return true;
      const by = el.getAttribute("aria-labelledby");
      if (by && by.split(/\s+/).some((id) => document.getElementById(id)?.textContent?.trim())) return true;
      if ((el as HTMLInputElement).labels && Array.from((el as HTMLInputElement).labels ?? []).some((l) => l.textContent?.trim())) return true;
      if (el.tagName === "BUTTON" && el.textContent?.trim()) return true;
      return Boolean(el.getAttribute("title")?.trim());
    };
    return visible.filter((el) => !hasName(el)).map((el) => el.outerHTML.slice(0, 120));
  });
}

test("every visible form control on the built tabs has an accessible name", async ({ page }) => {
  test.setTimeout(120_000);
  // Tab 1: scenario select and start button.
  await page.goto("/banking-agent");
  await expect(page.getByLabel("Customer scenario")).toBeVisible();
  expect(await unlabelledControls(page)).toEqual([]);

  // Self-check: the checker must catch an unlabelled field, or a pass above would mean nothing.
  await page.evaluate(() => {
    const probe = document.createElement("input");
    probe.id = "a11y-probe";
    document.querySelector("main")?.appendChild(probe);
  });
  expect(await unlabelledControls(page)).toEqual([expect.stringContaining("a11y-probe")]);
  await page.evaluate(() => document.getElementById("a11y-probe")?.remove());

  // Tab 2: conversation list and evaluation controls.
  await page.goto("/trace-evaluation");
  await expect(page.getByRole("heading", { level: 1, name: "Trace & Evaluation" })).toBeVisible();
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 4: the test customer form (starts from a preset, so every control is on screen).
  await page.goto("/test-agent-studio");
  await expect(page.getByRole("form", { name: "Test customer" })).toBeVisible({ timeout: 15_000 });
  expect(await page.getByRole("form", { name: "Test customer" }).locator("input, select, textarea").count())
    .toBeGreaterThan(12);
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 5: run setup (a test customer exists by now on a shared backend; create one so the form shows).
  const presets = (await (await page.request.get("/api/test-agents/options")).json()).presets;
  await page.request.post("/api/test-agents", { data: { ...presets[0].config, name: `A11y ${Date.now()}` } });
  await page.goto("/live-testing");
  await expect(page.getByRole("form", { name: "Run setup" })).toBeVisible({ timeout: 15_000 });
  expect(await page.getByRole("form", { name: "Run setup" }).locator("input, select").count()).toBe(5);
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 6: dashboard filters (the page builds its illustrative dataset on first visit).
  await page.goto("/pre-production");
  await expect(page.getByRole("group", { name: "Dashboard filters" })).toBeVisible({ timeout: 60_000 });
  expect(await page.getByRole("group", { name: "Dashboard filters" }).locator("input, select").count()).toBe(8);
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 7: monitoring filters (the page builds its simulated production dataset on first visit).
  await page.goto("/production-monitoring");
  await expect(page.getByRole("group", { name: "Monitoring filters" })).toBeVisible({ timeout: 60_000 });
  expect(await page.getByRole("group", { name: "Monitoring filters" }).locator("input, select").count()).toBe(6);
  expect(await unlabelledControls(page)).toEqual([]);

  // Annotation Consistency (Phase 16): the configuration, with its advanced settings open.
  await page.goto("/annotation-consistency");
  await expect(page.getByRole("heading", { name: "Consistency Agent configuration" })).toBeVisible({ timeout: 15_000 });
  await page.getByText("Advanced settings").click();
  await expect(page.getByLabel(/^Agent instructions/)).toBeVisible();
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 3: open the first seeded case so the full rating form is on screen.
  await page.goto("/annotation");
  const firstCase = page.locator(".conversation-list__item").first();
  await expect(firstCase).toBeVisible({ timeout: 15_000 });
  await firstCase.click();
  await expect(page.getByRole("form", { name: "Review" })).toBeVisible();
  const controls = await page.getByRole("form", { name: "Review" }).locator("input, select, textarea").count();
  expect(controls).toBeGreaterThan(10); // the form really rendered its rating fields
  expect(await unlabelledControls(page)).toEqual([]);

  // Tab 3, gold dataset view: filters and the calibration table.
  await page.getByRole("button", { name: /Gold dataset/ }).click();
  await expect(page.getByRole("group", { name: "Gold filters" })).toBeVisible({ timeout: 15_000 });
  expect(await page.getByRole("group", { name: "Gold filters" }).locator("input, select").count()).toBe(4);
  expect(await unlabelledControls(page)).toEqual([]);
});

test("every tab: one h1, no skipped heading levels, and no sideways scrolling at 1024 and 768 pixels", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop-1440", "one viewport project is enough; the test sets its own widths");
  test.setTimeout(180_000);
  const tabs = ["/banking-agent", "/trace-evaluation", "/annotation", "/annotation-consistency", "/test-agent-studio", "/live-testing",
    "/pre-production", "/production-monitoring"];
  for (const width of [1024, 768]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of tabs) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      // Dashboards build their datasets on a first visit; wait for the page body, not just the title.
      if (path.includes("pre-production")) await expect(page.getByRole("group", { name: "Dashboard filters" })).toBeVisible({ timeout: 60_000 });
      if (path.includes("production-monitoring")) await expect(page.getByRole("group", { name: "Monitoring filters" })).toBeVisible({ timeout: 60_000 });
      const layout = await page.evaluate(() => {
        const levels = [...document.querySelectorAll<HTMLElement>("h1, h2, h3, h4")]
          .filter((h) => h.offsetParent !== null).map((h) => Number(h.tagName[1]));
        return {
          h1: levels.filter((l) => l === 1).length,
          skipped: levels.filter((l, i) => i > 0 && l > levels[i - 1] + 1).length,
          overflow: document.documentElement.scrollWidth - window.innerWidth,
        };
      });
      expect(layout, `${path} at ${width}px`).toEqual({ h1: 1, skipped: 0, overflow: 0 });
    }
  }
});
