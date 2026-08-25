import { defineConfig } from "@playwright/test";

// Some environments pre-provision chromium at a pinned path; most machines
// use Playwright's own download. Honour the pin only if it really exists.
import { existsSync } from "node:fs";
const PINNED = process.env.PLAYWRIGHT_CHROMIUM ?? "/opt/pw-browsers/chromium";
const executablePath = existsSync(PINNED) ? PINNED : undefined;

// Ports are machine facts (other projects may hold 8000/5173). dev-setup.sh
// records the chosen ones in .env.local; honour them here too.
const API_PORT = process.env.API_PORT ?? "8000";
const WEB_PORT = process.env.WEB_PORT ?? "5173";
const DB_PORT = process.env.CONTINUITY_DB_PORT ?? "5432";

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 60_000,
  retries: 0,
  workers: 1, // one API + one DB: serialized on purpose
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [
    { name: "e2e", testMatch: /golden|failures/ },
    { name: "a11y", testMatch: /axe/ },
  ],
  webServer: [
    {
      command:
        `python3 -m uvicorn continuity.api.app:app --port ${API_PORT} --log-level warning`,
      cwd: "../../server",
      url: `http://localhost:${API_PORT}/healthz`,
      reuseExistingServer: true,
      timeout: 30_000,
      env: {
        CONTINUITY_ENV: "test",
        CONTINUITY_SECRET_KEY: "test-secret-key-not-for-prod",
        CONTINUITY_DATABASE_URL:
          `postgresql+psycopg://continuity_app:app@127.0.0.1:${DB_PORT}/continuity_test`,
        CONTINUITY_ADMIN_DATABASE_URL:
          `postgresql+psycopg://continuity:continuity@127.0.0.1:${DB_PORT}/continuity_test`,
        CONTINUITY_OBJECT_STORE_DIR: "/tmp/continuity-e2e-objects",
        CONTINUITY_WEB_URL: `http://localhost:${WEB_PORT}`,
        CONTINUITY_RATE_LIMIT_PER_MINUTE: "100000",
        CONTINUITY_AUTH_RATE_LIMIT_PER_MINUTE: "100000",
      },
    },
    {
      command: `pnpm dev --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: true,
      timeout: 30_000,
    },
  ],
});
