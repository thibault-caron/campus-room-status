# Step 4 Notes

Interface (app/providers/base.py):
- Provider has three async methods: list_buildings, list_rooms, and list_events(calendar_ids, start, end). Every requested calendar comes back in the result, with an empty list if it has no events.
- ProviderError says which Google API failed (admin or calendar), so /health can report each API's connection separately.
- create_provider(settings) picks the provider from GOOGLE_PROVIDER. google raises "not implemented" until step 10.
- app/domain/models.py adds the internal Building and Room. A room keeps its calendar_id (Google's resourceEmail) to fetch its events.

Converting Google's JSON (app/providers/google_format.py). The mock now uses this code, and the real provider will reuse it in step 10:
- Rooms:
  - code = resourceName, and name = the first line of userVisibleDescription, falling back to the code.
  - type = resourceType, falling back to resourceCategory.
  - A missing building, floor or capacity becomes null, null or 0.
  - A resource with no name or email is skipped and logged. On duplicate codes, the smallest resourceId wins, with a warning.
- Buildings: the address becomes one line, "10 rue de l'Innovation, 69000 Lyon".
- Events: each event's time and its timezone offset are converted correctly, and all-day events cover the local day. Private or untitled events become "Réservé". Cancelled events, and events the room itself declined, are flagged so the status rules ignore them.

Mock provider (app/providers/mock_provider.py and fixtures/*.json):
- 8 rooms in 2 buildings, plus BOX-01 with no building, to show the building: null case.
- On the day the server starts, the events are a scripted scenario timed relative to the startup time, so every status is visible right away. Rooms then change status naturally as time passes, which suits a live demo. Restarting the server resets it.

| Room       | Status at startup                                    |
|------------|------------------------------------------------------|
| AMPHI-A    | occupied, next course later                          |
| LAB-INFO-1 | upcoming (TP starts in 20 min)                       |
| LAB-INFO-2 | occupied by back-to-back TPs (group 1, then group 2) |
| SALLE-A101 | maintenance                                          |
| AMPHI-B    | available, conference in 3 h                         |
| SALLE-B101 | occupied by a private event ("Réservé")              |
| SALLE-B102 | available: its only events are cancelled or declined |
| BOX-01     | available, never booked                              |

- On other weekdays, there's a regular timetable of four slots per day, with about a third left free. Weekends are empty.
- Outage simulation: MOCK_FAIL_ADMIN and MOCK_FAIL_CALENDAR make the mock fail like Google would. The switches can also be flipped while the server runs.

! Type of ressource: every calendar resource is exposed as a room, including ones Google categorises as OTHER (bikes, projectors…) if the campus has any. Filtering to CONFERENCE_ROOM?

## Step 05

Step 5 (the two-level cache) is done. Ruff, the format check and mypy --strict are clean, and all 122 tests pass. I ran the suite three times because the background refresh is time-sensitive, with no flaky failures.

Generic layer (app/cache/refreshing.py), RefreshingValue:

┌───────────────┬─────────────────────────────────────────────────────────────────────┐
│   Situation   │                         What a request gets                         │
├───────────────┼─────────────────────────────────────────────────────────────────────┤
│ Nothing       │ It waits for one load, shared by all callers at that moment. If     │
│ cached yet    │ Google fails, it gets a 503 GOOGLE_UNAVAILABLE.                     │
├───────────────┼─────────────────────────────────────────────────────────────────────┤
│ Data still    │ The cached data, straight away.                                     │
│ fresh         │                                                                     │
├───────────────┼─────────────────────────────────────────────────────────────────────┤
│ Data expired  │ The old data straight away, while a refresh runs in the background. │
├───────────────┼─────────────────────────────────────────────────────────────────────┤
│ Refresh       │ The old data, for as long as needed.                                │
│ failed        │                                                                     │
└───────────────┴─────────────────────────────────────────────────────────────────────┘

- After a failure, Google isn't called again for CACHE_RETRY_DELAY (30 s, a new setting in .env.example). Otherwise, during an outage, every request would trigger another Google call.
- Unexpected errors are handled the same way: old data is served, and the error is logged with its stack trace.
- KeyedRefreshingCache is the same mechanism, one entry per key, capped at 256 entries (least recently used evicted).

Campus data (app/cache/campus_data.py), CampusData:
- Directory (buildings and rooms, Admin SDK): refreshed every CACHE_ROOMS_TTL. It has a case-insensitive room(code) lookup and building(id).
- Events (Calendar API): today and tomorrow for all rooms in a single call, refreshed every CACHE_EVENTS_TTL. It also refreshes at midnight even if that TTL hasn't expired. Yesterday's data stays served if Google is down at that moment.
- /schedule periods: served from the today/tomorrow data when they fall inside it, otherwise fetched once and cached.
- Statuses are never cached. Step 6 computes them per request from the cached events and the current time.
- Per-API health for /health: connected, last success, last error and latency for admin and calendar. last_sync is when the events were last fetched successfully.
- Startup: the app fills the cache when it starts, then a background task checks every 10 s and refreshes whatever has expired. If Google is down at startup, the API still starts, and requests get 503 until the data arrives.

Two choices to check:
1. Today plus tomorrow. This means a screen at 20:00 shows tomorrow's 08:00 course as next_event. On Friday evening, next_event is null because Monday is outside the window. Going to 4 days would cover weekends, at the cost of a larger Calendar request.
2. last_sync follows the events, not the room list. It's the data that changes, and the room list only refreshes hourly. I'll confirm this when building /health in step 8.

Two commits to make. The CONFERENCE_ROOM filter and step 5 touch different files, so they split cleanly:

git add "_Docs/Subject synthesis/08-open-questions.md" app/providers tests/providers
git commit -m "feat(provider): expose only CONFERENCE_ROOM resources"
git add .env.example app/config.py app/main.py app/cache tests/cache tests/test_app.py
git commit -m "feat(cache): two-level in-memory cache"

As I suggested earlier, this is a good point to start a fresh session: commit, run /clear, then "Read AGENTS.md and the 14 plan, do step 6". The memory notes will carry your workflow over.

## Stap 06

 GET /api/v1/buildings and GET /api/v1/rooms now work on the mock provider. ruff format, ruff check, mypy --strict and pytest are all clean, with 161 tests passing (up from 122). I haven't committed anything.

What changed
- New app/api/ package:
  - deps.py gives the routes the cache and the status rules.
  - views.py turns internal data into the contract JSON. Step 7 will reuse it for the room detail.
  - buildings.py and rooms.py are the two routes.
- app/main.py: mounts both routers under /api/v1. The status rules are built once at startup.
- app/domain/text.py: the case- and accent-insensitive comparison used by the maintenance rule is now shared, so the filters and the name sort use it too. status.py imports it and behaves the same.
- app/errors.py: an empty value such as ?building= now gets a French 400 message: "ne doit pas être vide".
- /rooms:
  - Statuses are computed on each request from the cached events and the current time.
  - filters only lists the filters that were given (Q10), and count is the number of rooms returned.
  - When nothing is cached and Google is down, the response is a 503. When data is cached, the stale data is served.
- Tests (tests/api/): they run the real app on the mock scenario and cover each filter, combinations, the contract example queries, every sort in both orders, the 9 kinds of invalid parameter, the 503 case and stale data being served.

Choices for you to check
1. sort=status order: I went from most to least available: available, upcoming, occupied, maintenance. Ties are broken by name. The brief doesn't define this order.
2. Case and accents: Q11 asks for case-insensitive filters. I also made them accent-insensitive (type=reunion matches "Réunion"), and applied the same to the values of status, sort and order (sort=STATUS works).
3. Default order: with no sort, rooms come back by code, and order=desc reverses that.
4. Empty filters: ?building= and ?type= return a 400 rather than an empty list.
5. Unknown building: if a room's buildingId isn't in the building list, the room gets {"id": X, "name": X} instead of null, so ?building=X still finds it.

Swagger still lists FastAPI's default 422 response, which we never send because it's remapped to 400. I've left that for the OpenAPI clean-up in step 11.

## Step 07

Step 07: room detail and schedule

GET /api/v1/rooms/{code}
- The room code ignores case (amphi-a works) and the response always gives the official code back.
- The response has the same fields as /rooms, including building and floor, plus schedule_today.
- schedule_today lists the active events that overlap the current day in campus time, in order. It comes from the cache that /rooms already uses, so it costs no extra call to Google.
- An unknown code returns 404 ROOM_NOT_FOUND.

GET /api/v1/rooms/{code}/schedule
- start and end are optional. start defaults to today and end to start + 1 day. end is not included, so 23→24 covers only the 23rd.
- end <= start returns 400 INVALID_DATE_RANGE. A period longer than SCHEDULE_MAX_DAYS (31 by default) also returns 400. A badly formatted date returns 400 INVALID_PARAMETER.

Changed files
- app/api/rooms.py: the two new routes.
- app/api/views.py: event_view now always returns an event. I added optional_event_view and events_view next to it.
- app/api/deps.py: new Config dependency, so routes can read the settings.
- tests/api/test_room_detail.py: 23 tests. They cover the 404, case handling, the today window, cancelled and declined events being hidden, 23→24 + 24→25 == 23→25 with no event twice, a daylight-saving week, every 400 case, the configurable cap, and Google being down.

Decisions made:
1. A period over the cap returns INVALID_DATE_RANGE with the message "La période demandée ne doit pas dépasser N jours", rather than INVALID_PARAMETER.
2. If only end is given, start is today.
3. The period field in the response shows the dates actually used, including the defaults, not only the parameters sent.
4. The dates are checked before the room lookup, so an unknown room with a bad date range gets a 400, not a 404.
5. When Google is down, today's schedule is still served from the cache. A period that was never fetched returns 503.

## step 08

Step 8 is in place: GET /api/v1/health now works, and ruff, ruff format, mypy (strict) and pytest all pass (189 tests). Nothing is committed.

What changed
- app/api/health.py (new): the route and a health_report(data) function. It reads only the cache and never calls Google itself, so the endpoint stays cheap.
  - healthy: data is cached and the last calls to both Google APIs succeeded.
  - degraded: data is cached, but the last call to one of the APIs failed, so old data is being served.
  - unhealthy: nothing is cached, so the other endpoints return 503.
  - *_connected: true only if the last call to that API succeeded.
  - last_sync: when the room events were last refreshed successfully.
  - response_time_ms: how long the most recent successful Google call took, as decided in Q9. It is 0 before any call.
  - version: comes from the package metadata.
- CampusData.has_data: true when both the room list and the events are cached, even if they are out of date.
- HealthStatus: a named type in app/schemas/health.py, used by the route.
- app/main.py: the health route is now registered.
- tests/api/test_health.py: 7 tests.
  - The healthy response, checked field by field.
  - unhealthy with HTTP 503 for each failure switch at startup (admin, calendar, both).
  - The 503 response appears in OpenAPI.
  - With a fake clock: healthy → degraded → healthy when Calendar fails then recovers, and degraded when Admin fails.

Decisions for you to confirm (not yet in 08-open-questions.md)
1. unhealthy returns HTTP 503 (the body still has the health format), while degraded returns 200. This lets the Docker healthcheck in step 12 and load balancers spot it without reading the body. If you'd rather always return 200, delete two lines in get_health.
2. A connection flag is false if the API has never been called. For example, with MOCK_FAIL_ADMIN, Calendar is never reached at startup, so google_calendar_api_connected is false too.
3. A failed call for a /schedule period outside today and tomorrow also counts. It sets Calendar to disconnected, so health shows degraded until the next Calendar call succeeds.

Not covered: there's no HTTP-level test for degraded. To make the cache expire, the test needs the fake clock, which the app doesn't accept, so that case is tested by calling health_report directly on the cache object.

## Step 9

requests over the limit now get a 429 in the standard error format. All checks pass (ruff, ruff format, mypy strict, pytest: 199 tests). Nothing is committed.

I didn't use slowapi, which the plan named. Once wired in, it never limited anything, even with a limit of 3 per minute. On FastAPI 0.165, routes from included routers no longer appear in app.routes. slowapi's middleware looks routes up there, finds nothing, and lets every request through without an error. I removed it and wrote a ~50-line middleware on limits, the library slowapi uses for its counting. The dependency is now limits instead of slowapi.

What changed
- app/rate_limit.py (new): RATE_LIMIT requests per client IP, one budget shared by all /api/v1 routes, counted in memory. Over the limit, it returns 429 RATE_LIMIT_EXCEEDED with a Retry-After header in seconds; the message gives the same number.
- Not counted: /api/v1/health, plus /docs and /openapi.json. Unknown URLs under /api/v1 do count.
- app/config.py: RATE_LIMIT is checked at startup, so a value like lots or 100/fortnight fails right away. Several limits can be combined, e.g. 10/second;100/minute.
- Swagger: the four data routes now list a 429 response; /health doesn't.
- Docs: .env.example, 09-tech-stack-python.md and 14-development-plan.md now describe limits instead of slowapi.
- tests/api/test_rate_limit.py covers:
  - the 429 body and header;
  - the budget being shared across routes;
  - /health and the docs pages not counting;
  - unknown API URLs counting;
  - separate counts per client IP;
  - the 429 showing in OpenAPI;
  - invalid RATE_LIMIT values.

Decisions to confirm
1. One shared budget per IP, not one per route. This is my reading of Q12 ("100 req/min/IP").
2. Unknown /api/v1/... URLs count against the budget.
3. Reverse proxies: behind a proxy, every client would share the proxy's IP, and therefore one budget. uvicorn has to run with --proxy-headers --forwarded-allow-ips=…. I noted this in the module; it belongs in the step 11 install docs and the step 12 Docker setup.
4. Counts are per process. With several uvicorn workers, each one counts separately. That matches the in-memory cache.

## Step 10

setting GOOGLE_PROVIDER=google now reads rooms, buildings and events from Google Workspace. Ruff, ruff format and mypy (strict) are clean, and pytest passes 216 tests (three runs, no flakes). Nothing is committed.

It has not been tried against a real Workspace domain. The tests use a fake Google server, and one live run (below) only got as far as Google refusing a fake key.

### What changed

- app/providers/google_provider.py (new), using the official Python client
  (google-api-python-client), as in 09 and your notes:  
  - Login: a service-account key that acts on behalf of GOOGLE_ADMIN_EMAIL, with the
      two read-only scopes only.  
  - Rooms and buildings: Admin SDK calendars.list and buildings.list, 500 per page,
      all pages read.  
  - Events: events.list on each room's calendar, with recurring events expanded,
      only the fields we use requested, and all pages read. The JSON goes through the    same conversion code as the mock.
  - Concurrency: the client is not async, so each call runs in a background thread,with at most 8 calls to Google at once.
  - Retries: the client retries 5xx, 429 and 403 rate-limit errors 3 times, waiting longer each time.
  - Errors: remaining HTTP, login and network errors become a ProviderError tagged  admin or calendar. The cache and /health already handle that.
- app/providers/__init__.py: create_provider returns the Google provider. The Googleient is only loaded in that mode.
- Dependencies: google-api-python-client, google-auth, google-auth-httplib2.        project.toml tells mypy to skip type checks for the client libraries, which ship no type information.                                                        
- gitignore / .env.example: secrets/ and service-account*.json are now ignored, so a key file can't be committed by accident.                                       
- Tests: tests/providers/test_google_provider.py has 17 tests. The real client builds the real URLs and a fake HTTP layer answers them, reusing the mock's room and building files, which are already in Google's format. They cover:
  - paging for buildings, rooms and events;
  - the query parameters sent;
  - the conversion matching the mock's;
  - errors (403, 401, 500, network);
  - retries;
  - the concurrency limit;
  - login acting as the admin with read-only scopes;
  - an unreadable key file.

  I also cut back the step 4 test that expected Google mode to say "not implemented".

Live check: I started the app in Google mode with a key generated just for the test. That sent a token request to Google's real login endpoint (oauth2.googleapis.com), with fake identities only. Google answered invalid_grant, which came back as admin: authentication failed. /health gave unhealthy/503 and /rooms gave 503, as intended.

### Decisions to confirm

1. Calendar not found (404/410): that one room gets no events and a warning is logged. The rest of the campus stays healthy rather than dropping to degraded. This covers a room deleted since the last room-list refresh. Any other Calendar error fails the whole refresh, and the old data is served.
2. events.list rather than FreeBusy: the screens need event titles and organizers, which FreeBusy doesn't give. The cost is one call per room on each refresh (every 2 minutes by default). For about 100 rooms that's well within Google's quotas, but worth knowing.
3. Fixed values, not settings: 8 concurrent calls, 3 retries, 15 s timeout. They're easy to turn into env variables if you want.
4. The admin account must be able to read the room calendars. Admins normally can. This goes in docs/google-setup.md in step 11.

Already in the code before this step, not fixed: when Admin is down at startup, the events refresh logs a full stack trace as an "unexpected" failure. It also happens on the mock with MOCK_FAIL_ADMIN. It's only noisy logging, and it's a one-line fix in campus_data.py if you want it.

## other

sdk google workspace python