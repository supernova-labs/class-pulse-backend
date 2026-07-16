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
existing `GET /sessions/{code}/questions`. One signal is also sent right after the
accept: it reconciles state on connect, which matters because reconnection is a
normal path (see the 60-minute cap below), and it closes the window between the
client's initial GET and the socket coming up.

Fan-out is dissolved rather than brokered: Cloud Run runs with `--max-instances=1`,
so a single process serves every socket and an in-process broker is correct. The data
model already allows only one active session at a time (`uq_sessions_one_active`), so
one instance is sufficient at workshop scale.

This guarantee is narrower than it looks: `--max-instances=1` caps instances **per
revision**, not per service. It holds *within* a revision, not across the transition
between two — see Consequences.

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
- **Rolling deploys break the broker's reach — a known, accepted hole.** Cloud Run
  applies `--max-instances=1` per revision, so during a rollout the old and new
  revisions coexist. Sockets stay pinned to the old revision while mutations land on
  the new one, and the new revision's in-process broker cannot reach them. Those
  sockets do not drop — they stay open and go deaf, so the client sees no error and
  has nothing to react to; it just shows stale data until it reconnects or the
  60-minute cap forces the issue. The initial invalidation on connect is what makes
  reconnection self-healing. The practical rule: **do not deploy during a live
  workshop.** Mitigating this properly means a real broker or a polling fallback —
  both re-introduce exactly what this ADR removes, so the cost is not worth paying
  for a deploy that only runs on push to `main`.
- **Each open socket holds a request slot.** Cloud Run's default concurrency is 80
  and REST shares those slots, so concurrency is raised to 200 explicitly.
- **Cloud Run caps requests at 60 minutes**, so a 2–3h workshop will drop sockets by
  design. Reconnection is a normal path; it costs one plain GET.
- Scale-to-zero survives idle, but an instance stays warm for a workshop's duration.
