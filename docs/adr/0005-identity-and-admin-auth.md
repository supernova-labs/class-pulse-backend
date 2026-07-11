# ADR 0005 — Anonymous participants and HMAC admin token

Date: 2026-07-11
Status: accepted

## Context

The product explicitly has no login (REQ: participants join with an optional name;
admin uses a single hardcoded password). We still need a stable identity for the
one-vote-per-participant rule and a way to protect moderation endpoints.

## Decisions

**Participants** are anonymous rows created at join. If no name is given the backend
materializes `Guest NN` (NN = participants in session + 1, assigned under the session
row lock so concurrent joins can't duplicate). The participant UUID travels
explicitly — query param on reads/votes, body field on question creation — and the
frontend persists it in localStorage per session code. Clearing storage mints a new
identity; accepted for a closed-room tool.

**Admin** logs in with the fixed password (`ADMIN_PASSWORD` env) and receives
`HMAC(password, "class-pulse-admin-v1")` as a bearer token. Verification is a
constant-time compare; the token is stateless (any instance validates it) and never
exposes the password to logs or localStorage. Rotating the env var invalidates all
tokens.

## Alternatives considered

- **Cookies/JWT sessions for participants**: login friction contradicts the product;
  a UUID in localStorage gives the same practical guarantee.
- **Token = the password itself**: would leak the password into every request and
  the browser's storage.
- **JWT with expiry**: adds a dependency and expiry UX for a single-admin demo tool
  with no session-revocation requirement.

## Consequences

- No user table, no password hashing, no account recovery — by design.
- `voted_by_me` is computed server-side from the explicit participant id, so the
  client never keeps a local vote mirror.
- The admin password is a deliberate product simplification; deployment sets it via
  GitHub secret → Cloud Run env var.
