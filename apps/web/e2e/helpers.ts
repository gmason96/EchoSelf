import { createHmac } from "node:crypto";
import type { APIRequestContext, Page } from "@playwright/test";
import { expect } from "@playwright/test";

const SECRET = "test-secret-key-not-for-prod";
export const API = `http://localhost:${process.env.API_PORT ?? "8000"}`;

export function sign(payload: string): string {
  return createHmac("sha256", SECRET).update(payload).digest("hex");
}

/** Complete a purchase through the UI up to the fake hosted checkout, then
 * deliver the signed webhook the way Stripe would. Returns the intake URL. */
export async function purchase(page: Page, request: APIRequestContext,
                               email: string, name: string): Promise<string> {
  // The fake checkout host doesn't exist; intercept and park there.
  await page.route("**/checkout.fake.local/**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<h1>Fake Checkout</h1>" }));
  await page.goto("/");
  await page.getByRole("button", { name: /Give the interviews/ }).click();
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Your email").fill(email);
  await page.getByRole("button", { name: /Continue to payment/ }).click();
  await page.waitForURL("**/checkout.fake.local/**");
  const csId = new URL(page.url()).pathname.replace("/", "");

  const payload = JSON.stringify({
    id: `evt_e2e_${csId}`,
    type: "checkout.session.completed",
    livemode: false,
    data: { object: {
      id: csId, payment_intent: `pi_e2e_${csId}`, amount_total: 14900,
      customer_details: { email }, metadata: {},
    } },
  });
  const r = await request.post(`${API}/api/public/stripe/webhook`, {
    data: payload,
    headers: { "stripe-signature": sign(payload),
               "content-type": "application/json" },
  });
  expect(r.ok()).toBeTruthy();

  const outbox = await (await request.get(`${API}/api/test/outbox`)).json();
  const welcome = [...outbox].reverse().find(
    (m: { template: string }) => m.template === "welcome_intake");
  const token = welcome.body.match(/token=([\w-]+)/)![1];
  return `/welcome?token=${token}`;
}

export async function intake(page: Page, welcomeUrl: string,
                             parentName: string): Promise<void> {
  await page.goto(welcomeUrl);
  await expect(page.getByText("Thank you for trusting us")).toBeVisible();
  // Trust sequence: the promise renders BEFORE any field asks for her mother.
  await expect(page.getByText("every cent back")).toBeVisible();
  await page.getByRole("button", { name: /tell us about your parent/i }).click();
  await page.getByLabel(/Their name/).fill(parentName);
  await page.getByPlaceholder(/Goes by/).fill(parentName.split(" ")[0]);
  await page.getByLabel(/Their phone number/).fill("+15555550142");
  await page.getByLabel(/Their timezone/).selectOption("America/Chicago");
  await page.getByLabel(/Three things you wish/)
    .fill("How she and Dad met; the bakery years; the move west");
  await page.getByRole("button", { name: /Send — we take it from here/ }).click();
  await page.waitForURL("**/archive");
}

export async function handoffAndSchedule(page: Page,
                                         request: APIRequestContext) {
  await expect(page.getByText("First: the introduction")).toBeVisible();
  await expect(page.getByText("your present is a person")).toBeVisible();
  await page.getByRole("button", { name: "I've sent it" }).click();
  await page.getByRole("button", { name: "They're expecting us" }).click();
  const d = new Date(Date.now() + 3 * 864e5);
  const iso = d.toISOString().slice(0, 10);
  await page.getByLabel("Date").fill(iso);
  await page.getByLabel(/Time/).fill("10:00");
  await page.getByRole("button", { name: "Set the call" }).click();
  await expect(page.locator(".schedule-card")).toContainText("morning");
  const overview = await (await page.request.get(
    `${API}/api/family/overview`)).json();
  return overview.interviews.find((i: { n: number }) => i.n === 1).id as string;
}
