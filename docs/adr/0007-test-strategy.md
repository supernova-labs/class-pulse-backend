# ADR 0007 — Tests against real Postgres with savepoint rollback

Date: 2026-07-11
Status: accepted

## Context

The business rules live substantially in the schema (partial unique index, composite
PK, composite FK) and in Postgres-specific SQL (`bool_or`, `FOR UPDATE`). Tests that
mock the database or run on SQLite would validate none of that.

## Decisions

1. **pytest runs against a real Postgres** — `classpulse_test`, a second database in
   the same Docker Compose container as dev (created by an initdb script), so dev
   data is never touched.
2. **Migrations are the fixture**: the session-scoped fixture runs
   `alembic downgrade base && upgrade head`, so every test run also validates the
   migration chain (and clears leftovers from crashed e2e runs).
3. **Savepoint-rollback isolation**: each test gets an `AsyncSession` bound to an
   outer transaction (`join_transaction_mode="create_savepoint"`) rolled back at
   teardown — pristine DB per test with zero truncate cost, while constraint
   violations still fire.
4. **The HTTP layer is exercised for real**: `httpx.AsyncClient(ASGITransport)`
   against the actual app with only `get_db` overridden.
5. The frontend's Playwright e2e reuses `classpulse_test` via its own backend on
   port 8001; both entry points reset the schema on start, and running them
   simultaneously is documented as unsupported.

## Alternatives considered

- **SQLite in-memory**: fast but silently skips every Postgres-specific invariant.
- **Truncate between tests**: correct but slower and needs table-order bookkeeping.
- **A third database for e2e**: cleaner isolation, judged not worth the extra moving
  part for a workshop project (reset-on-start achieves the same in practice).

## Consequences

- Tests require Docker up (the pre-commit hook checks and says so).
- The suite stays fast (~0.5s for 33 tests) despite hitting a real database.
- Schema bugs surface in tests, not in the first deploy's migration run.
