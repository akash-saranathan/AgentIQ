import { defineConfig, devices } from "@playwright/test";

// E2E runs against a real backend (port 8000) and the Vite dev server (port 5173).
// Start them first (see README), or let Playwright start the frontend via webServer.
export default defineConfig({
  testDir: "./e2e",
  outputDir: "../artifacts/playwright-results",
  fullyParallel: true,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop-1440", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "laptop-1280", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
  ],
  webServer: {
    command: "npm run dev -- --host 127.0.0.1",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
