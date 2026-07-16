# ADR 0002 — Polling over WebSockets for realtime

Date: 2026-07-11
Status: superseded by ADR 0008

## Context

The big screen and every participant must see new questions and vote counts "in real
time". Candidates: WebSockets from FastAPI, Supabase Realtime subscribed directly by
the frontend, or plain HTTP polling.

## Decision

Clients poll `GET /sessions/{code}/questions` every 2.5 seconds. The endpoint returns
the session envelope plus the fully ranked question list, and serves participant,
big screen and admin counters alike.

## Alternatives considered

- **WebSockets (FastAPI)**: true push, but adds connection lifecycle management,
  reconnection logic on flaky workshop Wi-Fi, and a traffic surface outside the
  OpenAPI contract — undermining the contract-drift CI check.
- **Supabase Realtime**: least backend code, but the frontend would gain a second
  backend dependency (anon key, client SDK) and part of the data flow would bypass
  the API contract entirely.

## Consequences

- Perceived latency ≤ one poll interval — imperceptible for a projected Q&A board.
- 100% of traffic is plain REST: trivial to test (pytest, Playwright), cache, debug
  with curl, and cover with the contract-drift check.
- One grouped SQL query per poll per client; at workshop scale (tens of clients)
  this is negligible. If it ever isn't, the endpoint is a natural cache point.
- Cloud Run can scale to zero; no long-lived connections pin instances.
