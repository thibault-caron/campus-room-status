# Campus Room Status

> La dispo, en direct.

Read-only REST API (`/api/v1`) exposing the real-time availability of campus rooms, backed by
Google Workspace Calendar resources (Admin SDK Directory API + Google Calendar API) with a
two-level in-memory cache. It feeds the "airport-style" corridor screens.

Status: **work in progress** — see the [development plan](<_Docs/Subject synthesis/14-development-plan.md>).

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python by itself).

```bash
cp .env.example .env          # defaults use the mock provider, no Google account needed
uv sync                       # create .venv and install dependencies
uv run uvicorn app.main:app --reload
```

- Swagger UI: <http://localhost:8000/docs>
- OpenAPI spec: <http://localhost:8000/openapi.json>

## Development

```bash
uv run pytest                 # tests
uv run ruff check .           # lint
uv run ruff format .          # format
uv run mypy                   # type check
```

## Documentation

- Subject synthesis and design decisions: [`_Docs/Subject synthesis/`](<_Docs/Subject synthesis/>)

## License

GPL-3.0 — see [LICENSE](LICENSE).
