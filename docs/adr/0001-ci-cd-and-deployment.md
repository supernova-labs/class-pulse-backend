# ADR 0001 — CI/CD and deployment architecture

Date: 2026-07-11
Status: accepted

## Context

Class Pulse needs automated quality gates on every PR and automated deployment on merge
to `main`. The product source of truth (SCOPE.md) fixes: backend on GCP, delivery via
PR merge, and a CI check that fails on OpenAPI contract drift. The GCP project is
`class-pulse-502114`; the production database is Supabase Postgres.

## Decisions

1. **Cloud Run (region `southamerica-east1`)** hosts the API as a container. Serverless
   fits the workshop usage pattern (bursts during events, zero traffic otherwise);
   min-instances=0 keeps cost at ~zero.
2. **GitHub Actions** builds the image, pushes to Artifact Registry
   (`class-pulse/api`), runs Alembic migrations against Supabase, then deploys.
   Migrations run *before* the new revision receives traffic.
3. **Auth via service-account key** stored as the `GCP_SA_KEY` repo secret
   (`github-deploy@` SA with `run.admin`, `artifactregistry.writer`,
   `iam.serviceAccountUser`). Keyless WIF was considered and declined for setup
   simplicity on a demo project.
4. **The OpenAPI contract is committed** (`openapi.json`). CI regenerates it from code
   and fails on any diff — the frontend generates its TypeScript types from this same
   file, so an uncommitted API change can never silently reach the client.
5. **ADR gate**: PRs touching architectural files (models, alembic, config, deps,
   Dockerfile, workflows) fail CI unless they also touch `docs/adr/` or carry the
   `no-adr` label.
6. **Runtime config via env vars** (`DATABASE_URL`, `ADMIN_PASSWORD`) injected from
   GitHub secrets at deploy time. Secret Manager was considered and declined at this
   scale.

## Consequences

- Merge to `main` is the only deployment path; there is no manual deploy step.
- Schema changes must ship with their Alembic migration in the same PR, and the
  migration runs against production Supabase during deploy.
- Rotating credentials = updating GitHub secrets + redeploying.
- Cold starts (~1-2s) are acceptable for a workshop tool.
