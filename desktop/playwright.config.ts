import { defineConfig } from "@playwright/test";

const BACKEND_PORT = 8011;
const WEB_PORT = 5174;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { outputFolder: "e2e-report", open: "never" }]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: "chrome",
    headless: true,
    viewport: { width: 1366, height: 768 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      // A throw-away database per run: the tests never touch the dev data.
      command: `cd ../backend && CAFEPOS_DATA_DIR=$(mktemp -d)/data CAFEPOS_LOG_DIR=$(mktemp -d)/logs PYTHONPATH=. .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port ${BACKEND_PORT}`,
      url: `http://127.0.0.1:${BACKEND_PORT}/openapi.json`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { CAFEPOS_API_TARGET: `http://127.0.0.1:${BACKEND_PORT}` },
    },
  ],
});
