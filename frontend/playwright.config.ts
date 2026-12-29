import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const python = process.env.PYTHON || "python";
export const e2eEnv = {
  MONGO_URI: process.env.MONGO_URI || "mongodb://localhost:27017",
  MONGO_DB: "athletix_e2e",
  EMAIL_OUTBOX_PATH: path.join(here, "test-results-outbox.jsonl"),
};

// Starts the real backend and frontend. MongoDB must already be running.
export default defineConfig({
  testDir: "./tests/e2e",
  globalSetup: "./tests/e2e/global-setup.ts",
  timeout: 45_000,
  globalTimeout: 15 * 60_000,
  expect: { timeout: 10_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: "http://localhost:5173",
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${python} -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: path.join(here, "..", "backend"),
      url: "http://127.0.0.1:8000/health/live",
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        ...e2eEnv,
        APP_ENV: "development",
        EMAIL_PROVIDER: "file",
        FRONTEND_BASE_URL: "http://localhost:5173",
        ACCESS_TOKEN_MINUTES: "1",
        EXPORT_POLL_INTERVAL_SECONDS: "1",
        EXPORT_STORAGE_DIR: path.join(here, "test-results-exports"),
      },
    },
    {
      command: "npm run dev -- --port 5173 --strictPort",
      url: "http://localhost:5173",
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
