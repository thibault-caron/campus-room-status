# 07 — Bonus features ("Pour aller plus loin")

## Analytics

- **Occupancy statistics** — `GET /analytics/occupancy`: occupancy rate per room, building,
  weekday, time slot. *(needs history → SQL DB)*
- **Availability prediction** — use history to detect recurring patterns.
- **CSV/PDF export** — `GET /analytics/report?format=csv`: usage report for administration.

## Real time

- **Configurable webhooks** — `POST /webhooks`: clients subscribe to events
  (room freed, booking created). *(subscriptions stored in DB; diff statuses on each refresh)*
- **WebSocket / SSE stream** — push status changes so consumers don't need to poll.
  *(Great fit for the corridor screens; SSE is simplest.)*

## Advanced search

- **Free slot search** — `GET /rooms/find-available?duration=2h&capacity_min=30&date=...`:
  automatically find a room matching criteria. *(FreeBusy over candidate rooms)*
- **Alternative room suggestion** — when a room is occupied, return similar available rooms
  (same building, close capacity).

## DevOps

- **Containerisation** — Dockerfile + Docker Compose (API + DB/Redis if any).

## Configuration & multi-tenant

- **Multi-campus** — support several Google Workspace organisations (one credentials set per tenant).
- **Closures management** — admin endpoint to mark rooms/buildings as closed over a period
  (→ can feed the `maintenance` status).

## Suggested priority (effort vs value)

1. Docker / Compose (cheap, expected in demo)
2. SSE stream (high value for screens)
3. Find-available + alternative suggestion (reuses cache/FreeBusy)
4. Closures endpoint (gives `maintenance` a real source; uses SQL)
5. Analytics + CSV export (uses SQL history; covers the DB skills)
6. Webhooks, multi-campus, prediction
