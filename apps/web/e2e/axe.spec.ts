import AxeBuilder from "@axe-core/playwright";
import { expect, request as pwRequest, test } from "@playwright/test";
import { API, handoffAndSchedule, purchase } from "./helpers";

/* WCAG 2.1 AA via axe on the surfaces that matter, plus the DESIGN_SYSTEM
   floors: ≥18px body everywhere, ≥20px transcript text on the story page —
   BY DEFAULT, not behind an accessibility mode. */

async function expectNoViolations(page: import("@playwright/test").Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.length}`))
    .toEqual([]);
}

const bodyFontPx = (page: import("@playwright/test").Page) =>
  page.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));

test("landing page: axe AA + 18px floor", async ({ page }) => {
  await page.goto("/");
  await expectNoViolations(page);
  expect(await bodyFontPx(page)).toBeGreaterThanOrEqual(18);
});

test("sign-in and dead-link pages: axe AA", async ({ page }) => {
  await page.goto("/archive");
  await expectNoViolations(page);
  await page.goto("/welcome?token=bogus-token-123456");
  await expectNoViolations(page);
});

test("welcome, intake form, archive, story page: axe AA + type floors",
     async ({ page, request }) => {
  test.setTimeout(180_000); // drives the full product first
  const welcomeUrl = await purchase(page, request,
                                    "axe.e2e@example.com", "Amara Diallo");
  await page.goto(welcomeUrl);
  await expectNoViolations(page);            // the promise screen
  await page.getByRole("button", { name: /tell us about your parent/i }).click();
  await expectNoViolations(page);            // the intake form
  await page.getByLabel(/Their name/).fill("Grace Diallo");
  await page.getByLabel(/Their phone number/).fill("+15555550177");
  await page.getByLabel(/Their timezone/).selectOption("America/Chicago");
  await page.getByLabel(/Three things you wish/).fill("The village; the war; Dad");
  await page.getByRole("button", { name: /Send — we take it from here/ }).click();
  await page.waitForURL("**/archive");
  const interviewId = await handoffAndSchedule(page, request);
  await request.post(`${API}/api/test/run-call`, {
    data: { interview_id: interviewId, persona: "dorothy" } });

  // Publish through a staff-authenticated API context.
  await request.post(`${API}/api/test/seed-staff`, {
    data: { email: "axe.ops@example.com", password: "operator-passphrase" } });
  const staff = await pwRequest.newContext({ baseURL: API });
  await staff.post("/api/auth/staff/login", {
    data: { email: "axe.ops@example.com", password: "operator-passphrase" } });
  const queues = await (await staff.get("/api/admin/qa-queues")).json();
  for (const s of queues.stories) {
    await staff.post(`/api/admin/stories/${s.id}/publish`,
                     { data: { approve: true } });
  }
  await staff.dispose();

  await page.goto("/archive");
  await expectNoViolations(page);            // the archive
  expect(await bodyFontPx(page)).toBeGreaterThanOrEqual(18);
  await page.locator(".story-row a").first().click();
  await expect(page.locator(".transcript p").first()).toBeVisible();
  await expectNoViolations(page);            // the story page
  const transcriptPx = await page.evaluate(() =>
    parseFloat(getComputedStyle(document.querySelector(".transcript")!).fontSize));
  expect(transcriptPx).toBeGreaterThanOrEqual(20);  // storyteller-surface floor
});
