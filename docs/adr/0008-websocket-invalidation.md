# ADR 0008 — WebSocket invalidation over polling

Date: 2026-07-16
Status: accepted
Supersedes: ADR 0002

## Context

ADR 0002 chose 2.5s polling and explicitly rejected WebSockets. Its three objections
were connection lifecycle on workshop Wi-Fi, traffic outside the OpenAPI contract,
and scale-to-zero on Cloud Run. Those objections remain factually correct; what
changed is the product's willingness to pay for the first and third in exchange for
a realtime feel. No latency pain was measured in a real workshop — this is a product
decision about perceived quality, not a fix for an observed defect.

An earlier attempt (PR #6) implemented SSE with an in-process broker and was closed
unmerged: with --max-instances=2 and no message broker, a client connected to one
instance never sees events published on the other.

## Decision

Clients subscribe to `WS /sessions/{code}/events`. The socket carries invalidation
only — `{"type": "changed"}`, no data. On each signal the client re-fetches the
existing `GET /sessions/{code}/questions`.

Fan-out is dissolved rather than brokered: Cloud Run runs with `--max-instances=1`,
making an in-process broker correct. The data model already allows only one active
session at a time (`uq_sessions_one_active`), so one instance is sufficient at
workshop scale.

## Alternatives considered

- **Broadcast the full payload**: `voted_by_me` is per-participant, so a single
  broadcast can't serve every client. Pushing vote state to the client trades a
  server-side truth for client-side drift after reconnect.
- **Recompute per connected client** (PR #6): N queries per mutation, amplified per
  client. Rejected in review.
- **Redis / Memorystore**: a correct broker for N instances, ~$45+/month to solve a
  problem that max-instances=1 removes for free.
- **Postgres LISTEN/NOTIFY**: free, but needs a sticky dedicated connection, which
  the Supabase pooler in transaction mode does not support.

## Consequences

- ADR 0002's contract objection is fully retired: FastAPI omits WebSocket routes from
  the OpenAPI schema, and since the socket carries no data, 100% of data traffic stays
  under the contract-drift check. `openapi.json` does not change.
- Load drops versus polling: clients fetch on change, not every 2.5s.
- Latency is one round-trip after the event instead of up to 2.5s.
- **No HA.** One instance is a single point of failure; a crash drops every socket.
- **Each open socket holds a request slot.** Cloud Run's default concurrency is 80
  and REST shares those slots, so concurrency is raised to 200 explicitly.
- **Cloud Run caps requests at 60 minutes**, so a 2–3h workshop will drop sockets by
  design. Reconnection is a normal path; it costs one plain GET.
- Scale-to-zero survives idle, but an instance stays warm for a workshop's duration.
