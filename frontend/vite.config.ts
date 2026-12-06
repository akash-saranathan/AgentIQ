/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Development: the Vite server proxies /api to the FastAPI backend (see README).
export default defineConfig({
  plugins: [react()],
  // Vitest keeps its own cache: two Vitest runs failed to load any test file while the dev server was rewriting the
  // shared node_modules/.vite cache (2026-12-05 and 2026-12-06; not reproduced since). Vitest sets VITEST.
  cacheDir: process.env.VITEST ? "node_modules/.vitest-cache" : "node_modules/.vite",
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: process.env.AGENTIQ_API_URL ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/tests/setup.ts"],
    globals: true,
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
