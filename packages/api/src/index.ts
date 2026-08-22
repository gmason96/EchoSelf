// Typed client over the OpenAPI-generated schema (src/schema.d.ts is
// machine-written from openapi.json; CI checks both for drift).
import type { paths } from "./schema";

export type Overview =
  paths["/api/family/overview"]["get"]["responses"]["200"]["content"]["application/json"];
export type Stories =
  paths["/api/family/stories"]["get"]["responses"]["200"]["content"]["application/json"];
export type HandoffDraft =
  paths["/api/family/handoff"]["get"]["responses"]["200"]["content"]["application/json"];
export type Me =
  paths["/api/auth/me"]["get"]["responses"]["200"]["content"]["application/json"];
export type IntakeBody = NonNullable<
  paths["/api/family/intake"]["post"]["requestBody"]
>["content"]["application/json"];

export class ApiError extends Error {
  constructor(public status: number, public detail: string) {
    super(detail);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* body wasn't json */ }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("application/json") ? res.json() : res.blob()) as Promise<T>;
}

export const api = {
  funnel: (event: { type: string; visitor_id?: string; path?: string }) =>
    call<void>("POST", "/api/public/funnel", event).catch(() => undefined),
  checkout: (email: string, name: string) =>
    call<{ checkout_url: string }>("POST", "/api/public/checkout", { email, name }),
  redeem: (token: string) => call<Me>("POST", "/api/auth/redeem", { token }),
  requestLink: (email: string) =>
    call<void>("POST", "/api/auth/request-link", { email }),
  me: () => call<Me>("GET", "/api/auth/me"),
  logout: () => call<void>("POST", "/api/auth/logout"),
  overview: () => call<Overview>("GET", "/api/family/overview"),
  intake: (body: IntakeBody) => call<unknown>("POST", "/api/family/intake", body),
  handoffDraft: () => call<HandoffDraft>("GET", "/api/family/handoff"),
  handoffSent: (id: string) =>
    call<unknown>("POST", `/api/family/interviews/${id}/handoff-sent`),
  handoffConfirmed: (id: string) =>
    call<unknown>("POST", `/api/family/interviews/${id}/handoff-confirmed`),
  schedule: (id: string, date: string, time: string) =>
    call<unknown>("POST", `/api/family/interviews/${id}/schedule`, { date, time }),
  stories: () => call<Stories>("GET", "/api/family/stories"),
  storyAudioUrl: (id: string) => `/api/family/stories/${id}/audio`,
  storyTranscript: (id: string) =>
    call<{ segments: Record<string, unknown>[] }>(
      "GET", `/api/family/stories/${id}/transcript`),
  exportArchive: () => call<Blob>("POST", "/api/family/export"),
  share: (name: string, email: string, scope: string) =>
    call<unknown>("POST", "/api/family/share", { name, email, scope }),
  audit: () => call<{ action: string; actor_type: string; at: string }[]>(
    "GET", "/api/family/audit"),
  declareMemorial: () => call<unknown>("POST", "/api/family/memorial", {}),
  requestDeletion: () =>
    call<{ message: string }>("POST", "/api/family/deletion"),
  cancelDeletion: () => call<void>("POST", "/api/family/deletion/cancel"),
  staffLogin: (email: string, password: string) =>
    call<void>("POST", "/api/auth/staff/login", { email, password }),
};
