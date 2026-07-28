# Deployment

## Topology

Two processes, one image:

- **api** — `uvicorn echoself.main:app` (serves API + web; in production the
  embedded worker is disabled because `ECHOSELF_ENV=production`)
- **worker** — `python -m echoself.worker` (scheduler + reconciliation; safe to
  run multiple replicas — leasing is a DB compare-and-swap)

Shared state lives entirely in PostgreSQL (+ media volume/S3 for voice
samples), so api and worker scale independently.

## Docker Compose (staging/local parity)

```bash
docker compose up --build
# open http://localhost:8000
```

Compose runs Postgres 16, Redis 7, the API, and a dedicated worker with sim
providers. Point `TELEPHONY_PROVIDER` etc. at real providers via environment
overrides when you have credentials.

## Production (AWS, Terraform skeleton)

`infra/terraform/` sketches the target: VPC, ECS Fargate services (api +
worker), ALB + ACM + Route 53, RDS PostgreSQL (encrypted, 7-day backups,
deletion protection), ElastiCache Redis, KMS, Secrets Manager, CloudWatch
logs. **It has not been applied** — review sizes, add your org's ECS task
definition module, then:

```bash
cd infra/terraform
terraform init && terraform plan -var domain_name=app.example.com
```

Production requirements:

- `ECHOSELF_ENV=production` (disables sim routes, demo clock, debug codes;
  requires `SECRET_KEY`)
- `SECRET_KEY` from Secrets Manager (long random string)
- `DATABASE_URL` pointing at RDS (`postgresql+psycopg2://…`)
- `PUBLIC_BASE_URL=https://<your domain>` — must match exactly for Twilio
  signature validation
- Run `make db-migrate` (or `python -c "from echoself.db import create_all;
  create_all()"`) as a release step; schema creation is idempotent
- Media dir on a shared volume or (preferably) refactor `MEDIA_DIR` to S3 with
  KMS — the signed-URL seam in `security.py` is where S3 presigned URLs go

## Health & monitoring

- `GET /v1/health` — liveness/readiness
- `GET /v1/metrics` — counter snapshot (calls scheduled/dispatched/answered,
  duplicates prevented, follow-ups, failures, tool usage) for scraping
- Logs are single-line JSON on stdout → CloudWatch; every line carries
  `request_id`, and call-path lines carry reminder/occurrence/call-run IDs

## Rollbacks

The schema is additive-only so far; rolling back the image is safe. Never roll
back past a migration without restoring the DB snapshot taken at release.
