# ADR 0006 — Read-only ended sessions, row-lock serialization and soft delete

Date: 2026-07-11
Status: accepted

## Context

Ended sessions are the per-class history and must be truly frozen: no joins, posts,
votes or moderation after `end_session` — even for requests in flight while the admin
clicks "Encerrar". Moderation deletes must not erase history.

## Decisions

1. **Every write path loads the session row with `SELECT ... FOR UPDATE`** before
   checking `status == 'active'`. `end_session` takes the same lock, so a write
   either commits before the end or observes `ended` and gets 409. The same lock
   serializes Guest-NN numbering for concurrent joins.
2. **Reads stay lock-free**: `GET .../questions` works on ended sessions (frozen
   view) and returns the session status so clients switch to read-only mode.
3. **Admin deletes are soft** (`deleted_at` timestamp): the question disappears from
   every listing (`WHERE deleted_at IS NULL`) but the row survives.
4. Marking answered is reversible (`status: open` clears `answered_at`) — a mis-click
   shouldn't need a DBA.

## Alternatives considered

- **Status check without lock**: TOCTOU — a vote in flight during end_session could
  commit after it (flagged in code review).
- **Conditional UPDATE ... WHERE status='active'**: works for single-statement writes
  but not for multi-step ones (join = count + insert).
- **Hard delete**: simpler queries, but history is a product feature.

## Consequences

- Writes serialize per session; at workshop scale contention is irrelevant.
- "Ended" is a terminal state; there is deliberately no reopen endpoint.
- Deleted rows remain for audit; nothing currently exposes them (a future admin
  "trash" view could).
