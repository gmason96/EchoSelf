# Continuity storefront

Landing page + Stripe Checkout (test mode) + post-purchase intake + funnel
events. Full operating instructions live in `../RUNBOOK.md`.

Dev: `docker compose up --build` from the repo root → http://localhost:8000

Deploy one-liners (⚠ operator approval required before any public deploy):
- Cloudflare Pages (static; set `CONFIG.STRIPE_PAYMENT_LINK` in index.html first):
  `npx wrangler pages deploy storefront/static --project-name continuity`
- S3 + CloudFront (static):
  `aws s3 sync storefront/static s3://YOUR-BUCKET --delete`
- Full stack (checkout API + events DB): run `docker compose up -d` on any
  small host behind HTTPS and set `BASE_URL` in `.env`.

Live flip = one env var: `STRIPE_SECRET_KEY` `sk_test_…` → `sk_live_…`
(plus the matching `STRIPE_WEBHOOK_SECRET`). Gated — see RUNBOOK.md.
