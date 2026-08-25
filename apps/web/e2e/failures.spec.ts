import { expect, test } from "@playwright/test";
import { API, intake, purchase } from "./helpers";

test("failure: expired or bogus magic link gets a kind dead-end", async ({ page }) => {
  await page.goto("/welcome?token=bogus-token-123456");
  await expect(page.getByText("That link has expired.")).toBeVisible();
  await expect(page.getByText("nothing is lost")).toBeVisible();
});

test("failure: DST-nonexistent time is refused with a human sentence",
     async ({ page, request }) => {
  const welcomeUrl = await purchase(page, request,
                                    "dst.e2e@example.com", "Dana Ellis");
  await intake(page, welcomeUrl, "Walter Ellis");
  await page.getByRole("button", { name: "I've sent it" }).click();
  await page.getByRole("button", { name: "They're expecting us" }).click();
  await page.getByLabel("Date").fill("2027-03-14");
  await page.getByLabel(/Time/).fill("02:30");
  await page.getByRole("button", { name: "Set the call" }).click();
  await expect(page.locator(".error")).toContainText("doesn't exist");
});

test("failure: tampered session cookie lands on sign-in, not an error dump",
     async ({ page, context }) => {
  await context.addCookies([{ name: "continuity_session", value: "forged.aaaa.bbbb",
                              url: `http://localhost:${process.env.WEB_PORT ?? "5173"}` }]);
  await page.goto("/archive");
  await expect(page.getByText("Sign in to your family's archive")).toBeVisible();
});

test("failure: wrong operator passphrase is refused", async ({ page, request }) => {
  await request.post(`${API}/api/test/seed-staff`, {
    data: { email: "ops.e2e@example.com", password: "operator-passphrase" } });
  await page.goto("/admin");
  await page.getByLabel("Email").fill("ops.e2e@example.com");
  await page.getByLabel("Passphrase").fill("wrong-passphrase");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator(".error")).toBeVisible();
});

test("failure: consent declined → no stories, state honest in overview",
     async ({ page, request }) => {
  const welcomeUrl = await purchase(page, request,
                                    "nope.e2e@example.com", "Nadia Ossei");
  await intake(page, welcomeUrl, "Ruth Ossei");
  const { handoffAndSchedule } = await import("./helpers");
  const interviewId = await handoffAndSchedule(page, request);
  const call = await (await request.post(`${API}/api/test/run-call`, {
    data: { interview_id: interviewId, persona: "decliner" },
  })).json();
  expect(call.disposition).toBe("declined_consent");
  expect(call.state).toBe("aborted_no_consent");
  await page.goto("/archive");
  await expect(page.getByText(/stories will appear here/)).toBeVisible();
});
