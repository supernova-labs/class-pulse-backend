# Class Pulse Backend — Architecture

Live Q&A API for workshops: participants join a session by code, ask questions and
vote; a projected big screen polls the ranked list; a single admin moderates. Product
source of truth: `SCOPE.md` in the workspace root. This document describes how the
backend is built; the ADRs under [`docs/adr/`](adr/) record why.

## System context

```
Participant / Big screen / Admin (React SPA, separate repo)
        │  REST + polling (2.5s)
        ▼
FastAPI on Cloud Run ──► Postgres (Supabase in prod, Docker Compose locally)
```

- One frontend, one API, one database. No queues, no cache, no websockets — realtime
  is client polling of a single endpoint ([ADR 0002](adr/0002-polling-over-websockets.md)).
- The OpenAPI schema (`openapi.json`, committed) is the contract between the repos:
  the frontend generates its TypeScript types from it, and CI fails on drift
  ([ADR 0001](adr/0001-ci-cd-and-deployment.md)).

## Stack

Python 3.13 · FastAPI · SQLAlchemy 2.0 async (asyncpg) · Alembic · Pydantic v2 ·
uv (packaging) · Ruff (lint/format) · pytest · Postgres 17.

## Module map

```
app/
├── main.py       create_app(): CORS, routers, /health
├── config.py     pydantic-settings (DATABASE_URL, ADMIN_PASSWORD); env > .env
├── db.py         Base (timezone-aware datetimes, eager server defaults), engine, get_db
├── models.py     the four tables and every DB-level invariant
├── schemas.py    the full request/response contract (all Pydantic)
├── deps.py       DbSession alias + require_admin (HTTPBearer)
├── security.py   admin token = HMAC(password, context); constant-time compares
├── services/     business logic: sessions.py (codes, lifecycle), questions.py
│                 (polling query, joins, votes, moderation)
└── routers/      thin HTTP layer: sessions.py (public), questions.py (votes public +
                  moderation admin), admin.py (login, session management)
scripts/          seed.py (idempotent demo data), export_openapi.py (contract dump)
alembic/          async env; migrations are the only way schema changes ship
tests/            pytest against real Postgres (savepoint rollback harness)
```

Routers stay thin (parse/validate/translate), services own queries and rules, and
invariants that must survive any code path live in the schema itself.

## Data model

```
sessions      id, name, code (unique), status active|ended, created_at, ended_at
participants  id, session_id FK, display_name, created_at
questions     id, session_id FK, participant_id, body(≤240), status open|answered,
              answered_at, deleted_at, created_at
votes         (question_id, participant_id) composite PK, created_at
```

DB-enforced invariants:

- **At most one active session** — partial unique index
  `uq_sessions_one_active ON sessions(status) WHERE status='active'`
  ([ADR 0003](adr/0003-single-active-session.md)).
- **One vote per participant per question** — the composite PK *is* the constraint
  ([ADR 0004](adr/0004-vote-model.md)).
- **A question's author belongs to its session** — composite FK
  `(participant_id, session_id) → participants(id, session_id)`.
- **Moderation deletes are soft** (`deleted_at`) so per-class history stays complete
  ([ADR 0006](adr/0006-ended-sessions-read-only.md)).

## Key flows

**Polling read** (`GET /sessions/{code}/questions`): one grouped query returns the
session envelope (so clients detect "ended" without an extra endpoint) plus every
visible question with `votes = count(*)` and `voted_by_me = bool_or(...)` for the
optional `participant_id` query param. Ordering: open before answered, votes desc,
`created_at` asc.

**Writes** (join, ask, vote, unvote, moderate, delete): load the session row with
`SELECT ... FOR UPDATE`, check `status == 'active'`, mutate, commit. The row lock
serializes every write against `end_session`, making "ended = read-only" race-free
and de-duplicating concurrent "Guest NN" numbering
([ADR 0006](adr/0006-ended-sessions-read-only.md)).

**Identity & auth**: participants are anonymous rows created at join
(`Guest NN` materialized server-side when no name is given); their UUID travels
explicitly in requests. The single admin logs in with a fixed password and receives
a stateless HMAC-derived token ([ADR 0005](adr/0005-identity-and-admin-auth.md)).

**Error semantics**: 404 unknown/invisible resource, 409 business-rule conflict
(session ended, active session exists), 401 bad admin credentials. All error shapes
are declared per-route so the OpenAPI contract is complete.

## Testing

pytest runs against a real Postgres (`classpulse_test`, same container as dev):
the session fixture applies Alembic migrations (validating them on every run),
each test runs inside a savepoint rolled back afterwards
([ADR 0007](adr/0007-test-strategy.md)). The frontend's Playwright e2e spawns this
backend on port 8001 against the same test database — never run both at once.

## Delivery

Pre-commit (`.githooks/`) runs ruff + pytest locally. CI runs lint, tests,
contract-drift and an ADR gate; merge to `main` builds the image, runs migrations
against Supabase and deploys to Cloud Run — see
[ADR 0001](adr/0001-ci-cd-and-deployment.md).

## ADR index

| # | Decision |
|---|----------|
| [0001](adr/0001-ci-cd-and-deployment.md) | CI/CD and deployment architecture (Cloud Run, committed contract, ADR gate) |
| [0002](adr/0002-polling-over-websockets.md) | Polling over WebSockets for realtime |
| [0003](adr/0003-single-active-session.md) | Single active session enforced by a partial unique index |
| [0004](adr/0004-vote-model.md) | Votes as composite-PK rows with idempotent endpoints |
| [0005](adr/0005-identity-and-admin-auth.md) | Anonymous participants and HMAC admin token |
| [0006](adr/0006-ended-sessions-read-only.md) | Read-only ended sessions, row-lock serialization and soft delete |
| [0007](adr/0007-test-strategy.md) | Tests against real Postgres with savepoint rollback |
