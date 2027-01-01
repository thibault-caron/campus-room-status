# Caching (Mise en cache)

Requests are answered from memory. Google is called in the background, so that the API stays fast,
stays within Google's quotas, and keeps working when Google does not.

## What is cached

| Level | Content | Source | Lifetime |
| --- | --- | --- | --- |
| Directory | Buildings and rooms | Admin SDK | `CACHE_ROOMS_TTL` (1 h) |
| Events | Today and tomorrow, all rooms | Calendar API | `CACHE_EVENTS_TTL` (2 min) |
| Schedules | One entry per room and period requested outside today and tomorrow | Calendar API | `CACHE_EVENTS_TTL` (2 min) |

The schedules level is filled on demand and keeps the 256 most recently used entries.

**Statuses are never cached.** Each request computes them from the cached events and the current
time. A room therefore becomes `occupied` at the exact start time, without waiting for a refresh.

## Life of an entry

1. **Startup**: the directory, then the events, are loaded before the first request is served. If
   Google fails, the API starts anyway.
2. **Fresh**: the cached data is returned.
3. **Expired**: the old data is returned immediately, and one refresh runs in the background. A
   task also checks the directory and events every 10 seconds, so they are refreshed even without
   traffic.
4. **Midnight** (campus time): the events level expires, whatever its age.

Simultaneous requests share a single refresh. They never trigger one Google call each.

The only requests that wait for Google are those with nothing in cache: the first request for a
schedule outside today and tomorrow, or any request after a failed startup.

## When Google is unavailable

| Situation | Data routes | `/health` |
| --- | --- | --- |
| Google works | Normal | `healthy`, 200 |
| Google fails, data in cache | **Last known data, 200** | `degraded`, 200 |
| Google fails, nothing in cache | `GOOGLE_UNAVAILABLE`, 503 | `unhealthy`, 503 |

- After a failure, Google is not called again for that entry before `CACHE_RETRY_DELAY` (30 s).
- Recovery is automatic: the next successful refresh brings `/health` back to `healthy`.
- `google_admin_api_connected` and `google_calendar_api_connected` give the result of the last
  call to each API. They are `false` if the API was never called.
- `last_sync` is the time of the last successful events refresh: the age of the data on screen.

**Limit:** the events level covers two days. If the Calendar API stays down past the end of the
second day, the cache holds no event for the current day and rooms appear `available`. Monitor
`degraded` and `last_sync` to act before that.

## Try it

Start with a simulated outage. The cache is empty, so this shows the `unhealthy` case:

```bash
MOCK_FAIL_CALENDAR=true uv run uvicorn app.main:app
```

- `/api/v1/health` answers 503 with `"status":"unhealthy"`.
- `/api/v1/rooms` answers 503 `GOOGLE_UNAVAILABLE`.
- `/api/v1/buildings` still answers 200: it only needs the Admin SDK.

The `degraded` case needs an outage that begins after startup. `MOCK_FAIL_*` are read at startup
only, so they cannot show it. The automated tests cover it:

```bash
uv run pytest tests/cache tests/api/test_health.py -v
```

## Tuning

| Goal | Setting | Trade-off |
| --- | --- | --- |
| See new bookings sooner | Lower `CACHE_EVENTS_TTL` (min. 10) | More Calendar calls |
| Use less quota | Raise `CACHE_EVENTS_TTL` | Bookings appear later. The brief recommends 60 to 300 |
| See new rooms sooner | Lower `CACHE_ROOMS_TTL` (min. 60) | The brief recommends at least 3600. A restart also reloads everything |
| Recover sooner after an outage | Lower `CACHE_RETRY_DELAY` (min. 1) | More calls while Google is failing |

Each events refresh makes one Calendar call per room. With 100 rooms and a lifetime of 120 s, that
is about 50 calls per minute, whatever the number of screens.

The code is in [`app/cache/`](../app/cache/).
