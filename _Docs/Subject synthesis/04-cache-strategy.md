# 04 — Cache strategy (MANDATORY)

## Why

- Google APIs have **quotas** (calls/minute) and add **network latency** on every call.
- Without cache, a single `GET /rooms` could trigger **one Calendar call per room**.
- → Implement an **in-memory cache** so incoming requests never hit Google directly.

## Two levels

| Data | Change frequency | Suggested TTL |
| --- | --- | --- |
| Buildings & rooms list (Admin SDK) | Very rare (room added/removed) | **1 h or more** |
| Events & availability (Calendar API) | Regular (class added/cancelled) | **1 to 5 min** |

Make both TTLs configurable via env (`CACHE_ROOMS_TTL`, `CACHE_EVENTS_TTL`).

## Expected behaviour (from the brief)

1. **At startup**: load data from Google and put it in cache (warm-up).
2. **Subsequent requests** are served from the cache while the TTL is not expired.
3. **When TTL expires**: data is refreshed from Google **in the background**
   (stale-while-revalidate — the request does not wait).
4. **If Google is unavailable** (network error, quota exceeded): **keep serving the last cached
   data instead of returning 503**. `/health` must reflect it
   (`google_admin_api_connected: false` / `google_calendar_api_connected: false`).

## Design notes

- Status (`available`/`occupied`/`upcoming`) must be **recomputed at request time** from cached
  events against `now` — events change every few minutes but status changes every second.
- Cache events for a **window** (e.g. today 00:00 → tomorrow 00:00 or now → now+24h) for all
  rooms, so `/rooms` and `/rooms/{code}` (`schedule_today`) are served from memory.
- `/rooms/{code}/schedule` for arbitrary periods: cache per `(room, start, end)` key with the
  events TTL, fetched on demand.
- Avoid **thundering herd**: a single in-flight refresh per key (lock / shared promise).
- Track per-source: `last_success`, `last_error`, `connected` flag → feeds `/health`.
- `last_sync` in `/health` = time of last successful refresh.
- Return **503 `GOOGLE_UNAVAILABLE`** only if Google fails **and** the cache is empty
  (e.g. startup failed).
- Optional: refresh on a scheduler (periodic job) instead of lazily on access — both satisfy
  "refresh in background".

## Documentation to write

"Mise en cache" section: levels, TTLs, refresh flow, degraded mode, how to tune.
