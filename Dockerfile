# syntax=docker/dockerfile:1

# --- Build: install the locked dependencies and the app into /app/.venv ---------------------
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first: this layer is reused until pyproject.toml or uv.lock changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

COPY README.md LICENSE ./
COPY app ./app
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-editable

# --- Runtime: no uv, no sources, unprivileged user ------------------------------------------
FROM python:3.12-slim

RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=build /app/.venv ./.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000

# /health answers 503 when there is no data to serve, which makes urlopen fail.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:8000' + os.environ.get('API_PREFIX', '/api/v1') + '/health', timeout=4)"]

# One process only: the cache and the rate-limit counters live in memory.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
