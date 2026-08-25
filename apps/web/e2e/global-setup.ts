import { execSync } from "node:child_process";

// Clean slate: truncate the test DB (sweep GUC lets append-only tables clear)
// and empty the E2E object store. Same list the pytest harness uses.
const TABLES = [
  "audit_log", "deletion_requests", "memorial_records", "artifacts", "stories",
  "redactions", "transcripts", "recordings", "consent_events", "calls",
  "reminders", "interview_transitions", "interviews", "share_grants",
  "custody_subscriptions", "refunds", "orders", "magic_links", "people",
  "families", "webhook_events", "funnel_events", "staff",
];

export default function globalSetup() {
  const sql = ["SELECT set_config('app.deletion_sweep','on',false);",
               ...TABLES.map((t) => `DELETE FROM ${t};`)].join(" ");
  execSync(
    `psql -h 127.0.0.1 -p ${process.env.CONTINUITY_DB_PORT ?? "5432"} -U continuity -d continuity_test -q -c "${sql}"`,
    { env: { ...process.env, PGPASSWORD: "continuity" } });
  execSync("rm -rf /tmp/continuity-e2e-objects && mkdir -p /tmp/continuity-e2e-objects");
}
