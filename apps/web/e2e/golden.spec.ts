import { expect, test } from "@playwright/test";
import { API, handoffAndSchedule, intake, purchase } from "./helpers";

test("golden path: purchase → intake → handoff → schedule → call(sim) → " +
     "publish → story → export", async ({ page, request, browser }) => {
  test.setTimeout(180_000); // the simulated call + pipeline is real work
  // 1–2. Buy through the real UI; webhook fulfills.
  const welcomeUrl = await purchase(page, request,
                                    "susan.e2e@example.com", "Susan Miller");

  // 3. Trust-sequenced welcome + intake.
  await intake(page, welcomeUrl, "Dorothy Miller");

  // 4. Warm handoff + letterpress scheduling.
  const interviewId = await handoffAndSchedule(page, request);

  // 5. The simulated call + pipeline + artifacts (test-only surface).
  const call = await (await request.post(`${API}/api/test/run-call`, {
    data: { interview_id: interviewId, persona: "dorothy" },
  })).json();
  expect(call.disposition).toBe("completed");

  // 6. Operator console: publish the stories, approve + deliver the clip.
  await request.post(`${API}/api/test/seed-staff`, {
    data: { email: "ops.e2e@example.com", password: "operator-passphrase" } });
  const admin = await browser.newPage();
  await admin.goto("/admin");
  await admin.getByLabel("Email").fill("ops.e2e@example.com");
  await admin.getByLabel("Passphrase").fill("operator-passphrase");
  await admin.getByRole("button", { name: "Sign in" }).click();
  await expect(admin.getByText("The number that decides everything")).toBeVisible();
  await expect(admin.getByText("Session-1 completion")).toBeVisible();
  const publishButtons = admin.getByRole("button", { name: "Publish" });
  while (await publishButtons.count()) {
    await publishButtons.first().click();
    await admin.waitForTimeout(150);
  }
  const clipRow = admin.locator(".qa-row", { hasText: "highlight_clip" });
  await clipRow.getByRole("button", { name: "Approve" }).click();
  await expect(clipRow.getByRole("button", { name: "Deliver" }))
    .toBeVisible({ timeout: 10_000 });
  await admin.close();

  // 7. The family reads the archive: chapters, story page, audio, consent badge.
  await page.goto("/archive");
  await expect(page.getByText("The Life Map")).toBeVisible();
  const firstStory = page.locator(".story-row a").first();
  await firstStory.click();
  await expect(page.getByText("Recorded with permission")).toBeVisible();
  await expect(page.locator("audio")).toBeAttached();
  await expect(page.locator(".transcript p").first()).toBeVisible();
  // Redaction held all the way to the reading surface:
  await expect(page.locator(".transcript"))
    .not.toContainText(/june/i);

  // 8. Export: free, complete, a real zip.
  const exp = await page.request.post(`${API}/api/family/export`);
  expect(exp.status()).toBe(200);
  expect(exp.headers()["content-type"]).toBe("application/zip");
  expect((await exp.body()).length).toBeGreaterThan(10_000);

  // 9. The vow footer is furniture on the archive.
  await page.goto("/archive");
  await expect(page.locator(".vow")).toContainText("Export everything");
  await expect(page.locator(".vow")).toContainText("Delete everything");
});
