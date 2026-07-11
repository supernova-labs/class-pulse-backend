# ADR 0003 — Single active session enforced by a partial unique index

Date: 2026-07-11
Status: accepted

## Context

The product runs one workshop at a time: exactly one session may be `active`, while
ended sessions accumulate as per-class history. This rule must hold even under
concurrent "create session" requests.

## Decision

A partial unique index enforces the rule in the schema:

```sql
CREATE UNIQUE INDEX uq_sessions_one_active ON sessions (status) WHERE status = 'active';
```

`create_session` simply inserts and translates the `IntegrityError` into a 409,
distinguishing it from a session-code collision by constraint name (code collisions
retry with fresh digits; rule violations don't).

## Alternatives considered

- **Application-level check** (`SELECT` then insert): TOCTOU race — two concurrent
  creates could both pass the check.
- **Advisory locks / serializable transactions**: heavier machinery for a rule the
  schema can state in one line.

## Consequences

- The invariant survives any code path — including scripts and manual SQL.
- Insert-and-catch replaces check-then-insert throughout the session lifecycle.
- Creating a new session requires explicitly ending the current one (surfaced in the
  admin UI as "Encerre a sessão ativa primeiro").
