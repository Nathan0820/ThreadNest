import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";
// One fresh folder per run for the test API's database, shared with the tests (workers inherit it).
process.env.BROWSER_TEST_DIR ??= mkdtempSync(
  join(tmpdir(), "threadnest-browser-tests-"),
);
export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "python3 scripts/test-backend.py",
      url: "http://127.0.0.1:8012/",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3100",
      url: "http://127.0.0.1:3100",
      reuseExistingServer: false,
      timeout: 90_000,
      env: {
        API_BASE_URL: "http://127.0.0.1:8012",
        APP_ORIGIN: "",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
