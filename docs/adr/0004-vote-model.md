# ADR 0004 — Votes as composite-PK rows with idempotent endpoints

Date: 2026-07-11
Status: accepted

## Context

Participants vote and unvote (toggle) on questions; each participant may hold at most
one vote per question; the board orders by vote count. Double-clicks and retried
requests must not corrupt counts.

## Decision

A vote is a row in `votes` whose composite primary key `(question_id, participant_id)`
*is* the one-vote rule. Endpoints are idempotent:

- `PUT /questions/{id}/vote` inserts; a duplicate-key error is swallowed → 204.
- `DELETE /questions/{id}/vote` deletes if present → 204 either way.

Counts are computed per query (`count(votes)`), never denormalized.

## Alternatives considered

- **Counter column on questions**: fast reads but requires transactional
  increment/decrement discipline everywhere; drift is silent and embarrassing on a
  projected screen.
- **Unique constraint + surrogate id**: same guarantees, one useless column.
- **Non-idempotent POST/„toggle" endpoint**: double-clicks and retries would flip
  state unpredictably; PUT/DELETE map exactly onto "I want this vote to exist / not".

## Consequences

- Vote counts are always correct by construction; no reconciliation jobs.
- The client can retry freely (and does — the frontend's optimistic toggle reconciles
  via the next poll).
- Counting at read time is one grouped aggregate in the polling query — fine at this
  scale, and a cache point if it ever isn't.
