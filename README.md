# Campus Room Status

> La dispo, en direct.

Read-only REST API (`/api/v1`) exposing the real-time availability of campus rooms, backed by
Google Workspace Calendar resources (Admin SDK Directory API + Google Calendar API) with a
two-level in-memory cache. It feeds the "airport-style" corridor screens.

## Endpoints

| Route | Content |
| --- | --- |
| `GET /api/v1/buildings` | Buildings and their floors |
| `GET /api/v1/rooms` | Rooms with live status, filters and sorting |
| `GET /api/v1/rooms/{code}` | One room with today's schedule |
| `GET /api/v1/rooms/{code}/schedule` | Events of a room over a period |
| `GET /api/v1/health` | State of the API and of its connection to Google |

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python by itself).

```bash
cp .env.example .env          # defaults use the mock provider, no Google account needed
uv sync                       # create .venv and install dependencies
uv run uvicorn app.main:app --reload
```

- Swagger UI: <http://localhost:8000/docs>
- OpenAPI spec: <http://localhost:8000/openapi.json>

Or with Docker, without installing anything else:

```bash
docker compose up --build
```

## Development

```bash
uv run pytest                 # tests
uv run ruff check .           # lint
uv run ruff format .          # format
uv run mypy                   # type check
```

## Documentation

- [Installation and operation](docs/installation.md): setup, configuration, mock data, Postman
- [Caching](docs/cache.md): levels, refresh, behaviour when Google is down
- [Error catalogue](docs/errors.md): codes, messages, what clients should do
- [Google APIs configuration](docs/google-setup.md): service account, delegation, room naming
- [Postman collection](postman/)
- Subject synthesis and design decisions: [`_Docs/Subject synthesis/`](<_Docs/Subject synthesis/>)

## License

GPL-3.0 — see [LICENSE](LICENSE).
