import { defineConfig } from "@playwright/test";

// Chromium is pre-provisioned at a pinned path (mismatched registry version
// is expected in this environment — executablePath overrides the lookup).
const executablePath = "/opt/pw-browsers/chromium";

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 60_000,
  retries: 0,
  workers: 1, // one API + one DB: serialized on purpose
  use: {
    baseURL: "http://localhost:5173",
    launchOptions: { executablePath },
  },
  projects: [
    { name: "e2e", testMatch: /golden|failures/ },
    { name: "a11y", testMatch: /axe/ },
  ],
  webServer: [
    {
      command:
        "python3 -m uvicorn continuity.api.app:app --port 8000 --log-level warning",
      cwd: "../../server",
      url: "http://localhost:8000/healthz",
      reuseExistingServer: true,
      timeout: 30_000,
      env: {
        CONTINUITY_ENV: "test",
        CONTINUITY_SECRET_KEY: "test-secret-key-not-for-prod",
        CONTINUITY_DATABASE_URL:
          "postgresql+psycopg://continuity_app:app@127.0.0.1:5432/continuity_test",
        CONTINUITY_ADMIN_DATABASE_URL:
          "postgresql+psycopg://continuity:continuity@127.0.0.1:5432/continuity_test",
        CONTINUITY_OBJECT_STORE_DIR: "/tmp/continuity-e2e-objects",
        CONTINUITY_WEB_URL: "http://localhost:5173",
        CONTINUITY_RATE_LIMIT_PER_MINUTE: "100000",
        CONTINUITY_AUTH_RATE_LIMIT_PER_MINUTE: "100000",
      },
    },
    {
      command: "pnpm dev",
      url: "http://localhost:5173",
      reuseExistingServer: true,
      timeout: 30_000,
    },
  ],
});
