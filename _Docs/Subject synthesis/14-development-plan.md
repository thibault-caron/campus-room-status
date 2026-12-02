# 14 — Development plan (Python / FastAPI)

Stack: [09](09-tech-stack-python.md). Decisions: [08](08-open-questions.md).
Each step is **one commit (or a short series)** on `preprod`. Every step leaves the project
green: `ruff check`, `mypy`, `pytest`. Commit messages follow Conventional Commits
(`type(scope): summary`).

The order is chosen so the app **runs end-to-end on the mock provider before any Google code is
written**. The real Google provider plugs in late, behind an interface that is already tested.

| # | Commit | Content | Done when |
| --- | --- | --- | --- |
| 0 | `docs(synthesis): settle open questions and plan` | 08 decisions, 02/03/05 aligned, this plan | — |
| 1 | `chore: scaffold FastAPI project` | `uv` + `pyproject.toml` (ruff, mypy, pytest config), `app/main.py`, `app/config.py` (pydantic-settings), `.env.example`, `.gitignore`, minimal README, GitHub Actions CI (lint + type + test) | `uv run uvicorn app.main:app` serves `/docs`; CI green |
| 2 | `feat(api): contract schemas and error handling` | Pydantic models = contract (`Event`, `BuildingRef`, `Building`, `Room`, `RoomDetail`, responses, `ErrorBody`); `UTC Z` datetime serializer; exception handlers → standard error JSON (400 `INVALID_PARAMETER`/`INVALID_DATE_RANGE`, 404 `ROOM_NOT_FOUND`/`NOT_FOUND`, 500, 503); FastAPI 422 remapped to 400 | Tests check the JSON shape of each model and error against the examples in [02](02-api-contract.md) |
| 3 | `feat(domain): room status rules` | `services/status.py`: pure function `(events, now, settings) → status, current, next`; half-open intervals, `UPCOMING_THRESHOLD_MINUTES`, `MAINTENANCE_KEYWORDS` (accent/case-insensitive), cancelled/declined filtering, all-day events, private → `"Réservé"` | Unit tests with a frozen clock: back-to-back at 11:00, boundary of 30 min, maintenance priority, all-day, empty day |
| 4 | `feat(provider): provider interface and mock provider` | `providers/base.py` (`list_buildings`, `list_rooms`, `list_events(calendar_ids, start, end)`, raw→domain mapping incl. `code = resourceName`, name fallback, duplicate codes); `providers/mock_provider.py` + JSON fixtures (≥ 2 buildings, ~8 rooms), events generated relative to today, failure switches | Tests: mapping rules, duplicate detection, generated day covers all 4 statuses |
| 5 | `feat(cache): two-level in-memory cache` | `cache/store.py`: rooms TTL (≥ 1 h) + events TTL (1–5 min), startup warm-up, stale-while-revalidate background refresh, serve-stale on error, single-flight per key, per-source health (`connected`, `last_success`, `last_latency_ms`); on-demand cache for `/schedule` periods | Tests: hit/miss, expiry triggers one refresh, Google failure → stale data served and `connected=false`, empty cache + failure → 503 |
| 6 | `feat(api): buildings and rooms list` | `GET /buildings`, `GET /rooms` with filters (case-insensitive), `sort`/`order`, validation → 400, `filters` echo, `count` | httpx tests on the mock: each filter, combinations, invalid params |
| 7 | `feat(api): room detail and schedule` | `GET /rooms/{code}` (case-insensitive, `building`/`floor` included, `schedule_today` in campus TZ), `GET /rooms/{code}/schedule` (exclusive `end`, defaults, 31-day cap) | Tests: 404, today window, period tiling `23→24` / `24→25` without duplicates, `end <= start` → 400 |
| 8 | `feat(api): health endpoint` | `GET /health`: `healthy`/`degraded`/`unhealthy`, `*_connected` flags from the cache, `last_sync`, `response_time_ms`, version from package metadata | Tests with mock failure switches |
| 9 | `feat(api): rate limiting` | `limits` + ASGI middleware (slowapi incompatible with current FastAPI), `RATE_LIMIT` setting, 429 in the standard error format | Test exceeding a low limit |
| 10 | `feat(google): Google Workspace provider` | `providers/google_provider.py`: service account + DWD (`with_subject`), read-only scopes, Admin SDK `buildings.list` / `calendars.list` (pagination), Calendar `events.list` per room (`singleEvents=true`, `orderBy=startTime`, time window), batching/concurrency limit, errors → provider exceptions; `GOOGLE_PROVIDER=mock\|google` | Tests with recorded/mocked HTTP responses; manual check against a real domain if available |
| 11 | `docs: operations and API documentation` | `docs/installation.md`, `docs/cache.md` (Mise en cache), `docs/errors.md` (catalogue), `docs/google-setup.md` (GCP project, DWD, scopes, room naming convention from Q1, maintenance events from Q2); OpenAPI examples/descriptions polished; `postman/` collection with tests + environment | A fresh clone can be installed and demoed by following the docs only |
| 12 | `chore: docker image and compose` | Multi-stage `Dockerfile`, `docker-compose.yml`, healthcheck on `/api/v1/health` | `docker compose up` serves the API on the mock |
| 13+ | `feat(bonus): …` | One commit series per bonus from [07](07-bonus-features.md) (e.g. SSE stream, closures + PostgreSQL, analytics, Redis) | Per feature |

## Notes

- Steps 2–9 only depend on the mock, so the API can be shared with the JVSI class (for their
  screens) right after step 8, before Google access exists.
- If Google access arrives early, step 10 can move just after step 5. The interface from step 4
  isolates it.
- Tag `v1.0.0` after step 12 (version shown in `/health`), then merge `preprod` → `main`.
