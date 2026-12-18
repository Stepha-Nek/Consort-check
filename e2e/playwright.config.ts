import { defineConfig, devices } from "@playwright/test";

// The tests run against the docker-compose.yaml stack. globalSetup starts a
// separate compose project for them on spare ports (so it doesn't clash with a
// stack you already have up) and globalTeardown removes it with its data.
//
//   E2E_APP_PORT / E2E_DB_PORT   host ports for that stack (default 18100 / 15532)
//   E2E_BASE_URL                 test an app that's already running instead; no stack is started
//   E2E_KEEP_STACK=1             leave the stack running afterwards, for debugging
const appPort = process.env.E2E_APP_PORT ?? "18100";
export const baseURL = process.env.E2E_BASE_URL ?? `http://localhost:${appPort}`;

export default defineConfig({
  testDir: "./tests",
  globalSetup: "./global-setup.ts",
  globalTeardown: "./global-teardown.ts",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
