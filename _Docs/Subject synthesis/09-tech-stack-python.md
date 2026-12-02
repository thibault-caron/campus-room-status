# 09 — Tech stack (proposal)

## Recommendation: Python 3.12 + FastAPI

| Concern | Choice | Why |
| --- | --- | --- |
| Language | **Python 3.12+** | Official Google client libraries, quick to write, readable |
| Web framework | **FastAPI** | **Generates the Swagger/OpenAPI spec automatically** from code (`/docs`, `/openapi.json`) — one deliverable done for free and always in sync |
| Schemas / validation | **Pydantic v2** | Response models enforce the exact JSON contract; query param validation (`Literal["asc","desc"]`, `int`, `ge=0`) → 400 |
| Settings | **pydantic-settings** | Typed config from `.env` (→ `.env.example`) |
| Google auth | **google-auth** | `service_account.Credentials(...).with_subject(admin_email)` for domain-wide delegation |
| Google APIs | **google-api-python-client** (`discovery.build("admin","directory_v1")`, `build("calendar","v3")`) | Official clients; batch requests supported |
| In-memory cache | Custom small TTL cache (dict + timestamps + `asyncio.Lock`) or **cachetools** | Need stale-while-revalidate + serve-stale-on-error, which off-the-shelf TTL caches don't do → a ~100-line custom layer is clearer and good presentation material |
| Background refresh | **asyncio tasks** on lifespan startup (or **APScheduler**) | Warm-up at startup + periodic refresh |
| Rate limiting (429) | **limits** + small ASGI middleware | slowapi was the first choice, but its middleware cannot see routes of included routers on recent FastAPI (seen on 0.165) and exempts everything |
| Server | **uvicorn** | ASGI server |
| Tests | **pytest**, **pytest-asyncio**, **httpx** (TestClient), **respx**/mocks, **freezegun** / `time-machine` | Unit tests of status rules with a frozen clock; Google mocked |
| Quality | **ruff** (lint + format), **mypy** | |
| Packaging | **uv** (or Poetry) | Fast, lockfile |
| Containers (bonus) | **Docker** + **Docker Compose** | Multi-stage image |
| DB (bonus: analytics, closures, webhooks) | **PostgreSQL** + **SQLAlchemy 2 / SQLModel** + **Alembic** | Covers the "relational DB" skill |
| NoSQL (bonus/optional) | **Redis** | Shared cache if several instances; covers the "NoSQL" skill |
| Real time (bonus) | **SSE** via `sse-starlette` (or FastAPI WebSockets) | Screens subscribe instead of polling |
| Docs deliverables | Swagger (auto), **Postman collection** (import `openapi.json` into Postman then add examples/tests), Markdown docs in `docs/` | |

## Architecture sketch

```
app/
  main.py                 # FastAPI app, lifespan (warm-up + background refresh), routers
  config.py               # Settings (.env)
  api/v1/                 # routers: buildings, rooms, health (+ analytics, stream bonus)
  schemas/                # Pydantic models = the contract (Event, Room, Building, Error...)
  services/
    room_service.py       # filters, sort, status computation (pure, unit-testable)
    status.py             # available/occupied/upcoming/maintenance rules
  providers/
    base.py               # GoogleProvider interface (list_buildings, list_rooms, list_events, freebusy)
    google_provider.py    # real implementation (Admin SDK + Calendar)
    mock_provider.py      # fixtures for dev/demo/tests without Google access
  cache/
    store.py              # TTL cache w/ stale-while-revalidate + serve-stale-on-error
  errors.py               # exception → standard error JSON
tests/
docs/                     # install, cache, errors, google-setup
postman/
.env.example
Dockerfile, docker-compose.yml
```

Key idea: a **provider interface** with a mock implementation → you can develop, test and
demo even without (or before getting) Google Workspace admin access.

## Alternatives

See [10 — TypeScript](10-alt-stack-typescript.md), [11 — Rust](11-alt-stack-rust.md), [13 — Java](13-alt-stack-java.md) and the
[comparison](12-stack-comparison.md).
