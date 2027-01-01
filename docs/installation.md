# Installation and operation

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs the right Python
  (3.12 or later) by itself.
- Git.
- A Google account is **not** needed: the default provider serves mock data.

## Install and run

```bash
git clone https://github.com/thibault-caron/campus-room-status.git
cd campus-room-status
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload
```

On Windows, use `copy` instead of `cp`.

Check that it works:

```bash
curl http://localhost:8000/api/v1/health
```

The answer contains `"status":"healthy"`. Then open:

- Swagger UI: <http://localhost:8000/docs>
- OpenAPI spec: <http://localhost:8000/openapi.json>

## Mock data

The mock provider has 8 rooms in 2 buildings. At startup, every status is visible:

| Room | Status at startup |
| --- | --- |
| `AMPHI-A` | `occupied`, next course later |
| `LAB-INFO-1` | `upcoming` (starts within 20 min) |
| `LAB-INFO-2` | `occupied`, two back-to-back events |
| `SALLE-A101` | `maintenance` |
| `AMPHI-B` | `available`, conference in about 3 h |
| `SALLE-B101` | `occupied` by a private event, shown as `Réservé` |
| `SALLE-B102` | `available`: its events are cancelled or declined |
| `BOX-01` | `available`, no building, never booked |

Event times are relative to the startup time, so statuses change as time passes. **Restart the
server just before a demo** to get this table back. Other weekdays have a regular timetable, and
weekends are empty.

## Configuration

Settings come from environment variables or from `.env`; environment variables win. They are read
at startup, so restart after a change. An invalid value stops the startup with a message naming
the variable.

| Variable | Default | Effect |
| --- | --- | --- |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `API_PREFIX` | `/api/v1` | Prefix of every route. The class contract requires the default |
| `CAMPUS_TIMEZONE` | `Europe/Paris` | Defines "today" and day boundaries. Responses stay in UTC |
| `UPCOMING_THRESHOLD_MINUTES` | `30` | A free room is `upcoming` if its next event starts sooner than this |
| `MAINTENANCE_KEYWORDS` | `maintenance` | Comma-separated words that mark an event as maintenance. `.env.example` also sets `travaux` |
| `SCHEDULE_MAX_DAYS` | `31` | Longest `/schedule` period |
| `CACHE_ROOMS_TTL` | `3600` | See [cache.md](cache.md) |
| `CACHE_EVENTS_TTL` | `120` | See [cache.md](cache.md) |
| `CACHE_RETRY_DELAY` | `30` | See [cache.md](cache.md) |
| `RATE_LIMIT` | `100/minute` | Requests per client IP, shared by all routes except `/health` |
| `CORS_ORIGINS` | `*` | Web pages allowed to call the API from a browser: `*`, or comma-separated origins. Empty: same origin only |
| `GOOGLE_PROVIDER` | `mock` | `mock` or `google` |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | empty | Required with `google`. See [google-setup.md](google-setup.md) |
| `GOOGLE_ADMIN_EMAIL` | empty | Required with `google` |
| `GOOGLE_CUSTOMER_ID` | `my_customer` | The default means "the customer of the admin account" |
| `MOCK_FAIL_ADMIN` | `false` | Mock only: the Admin SDK fails from startup |
| `MOCK_FAIL_CALENDAR` | `false` | Mock only: the Calendar API fails from startup |
| `MOCK_CONTROLS` | `false` | Mock only: adds `PUT /mock/outage`. See [cache.md](cache.md#demo-the-degraded-mode) |

## Run on a server

```bash
uv sync --locked --no-dev
uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- **Use a single process.** The cache and the rate-limit counters live in memory. With
  `--workers N`, each worker has its own copies: N times more Google calls, and a rate limit up to
  N times higher.
- **Behind a reverse proxy**, add `--proxy-headers --forwarded-allow-ips=<proxy ip>`. Otherwise
  all clients appear to have the proxy's IP and share one rate-limit budget.
- **Monitoring**: poll `GET /api/v1/health`. It returns 200 for `healthy` and `degraded`, and 503
  for `unhealthy`.
- **Browser clients** (for example, a corridor screen web page) can call the API from any origin by
  default. To allow only known pages, list their origins in `CORS_ORIGINS`, with the scheme and
  port: `https://screens.campus.example`. CORS only restricts browsers; it is not access control.

## Run with Docker

Requires Docker with Compose 2.24 or later. From a fresh clone, this serves the mock data on
<http://localhost:8000>:

```bash
docker compose up --build
```

Add `-d` to run in the background, then `docker compose logs -f` to read the logs and
`docker compose down` to stop.

- **Settings** come from `.env` if the file exists. Run `docker compose up -d` again after a change.
- **Another port:** `PORT=8080 docker compose up`.
- **Health:** `docker compose ps` shows `healthy` or `unhealthy`, from `/api/v1/health`. The
  degraded mode counts as healthy, because data is still served. Docker does not restart an
  unhealthy container: the API recovers by itself when Google is back.
- **Rate limit:** depending on the Docker setup, the API may see Docker's gateway address instead of
  the real client address. All clients then share one budget: raise `RATE_LIMIT`, or use a reverse
  proxy and set `FORWARDED_ALLOW_IPS=<proxy ip>` in `.env`.

For real Google data, follow [google-setup.md](google-setup.md) to create
`secrets/service-account.json`, set `GOOGLE_ADMIN_EMAIL` in `.env`, then run:

```bash
docker compose -f docker-compose.yml -f docker-compose.google.yml up --build
```

The key is mounted when the container starts and is never copied into the image. The container runs
as user 1000, which must be able to read the file. If the log shows `Permission denied`, run
`sudo chown 1000 secrets/service-account.json`.

## Postman

1. In Postman, import the files of [`postman/`](../postman/).
2. Select the **Campus Room Status - local** environment.
3. Send requests one by one, or run the whole collection: each request has tests.

The **Campus Room Status - mode dégradé** collection is a separate demo that needs
`MOCK_CONTROLS=true`: see [cache.md](cache.md#demo-the-degraded-mode).

To test another API that follows the class contract, change `baseUrl`, `roomCode` and `buildingId`
in the environment.

From the command line, with Node.js:

```bash
npx newman run postman/campus-room-status.postman_collection.json \
  -e postman/local.postman_environment.json
```

## Development checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

CI runs the same four commands on each push to `main` or `preprod`, and on pull requests.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `address already in use` | Another program uses port 8000. Add `--port 8001`, or `PORT=8001` with Docker |
| Startup stops on a validation error | The message names the invalid variable. Compare it with `.env.example` |
| `GOOGLE_PROVIDER=google requires …` | Fill in the listed variables, or go back to `mock` |
| `/health` is `unhealthy` | Nothing could be loaded. With the mock, check that `MOCK_FAIL_*` are `false`. With Google, see [google-setup.md](google-setup.md#troubleshooting) |
| Every request answers 429 | The limit is reached. Wait for the time given in `Retry-After`, or raise `RATE_LIMIT` |
