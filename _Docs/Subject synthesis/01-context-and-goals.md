# 01 — Context & goals

## Context

- The school is opening a **new campus** and wants to modernise room management.
- Mission: develop an **API for consulting room availability**, displayed on **giant screens in
  corridors** (like airport / train-station departure boards).
- **Inter-class project**:
  - **JVSI** class (Jeux Vidéo et Systèmes Interactifs) builds the **display front-end**.
  - **We** provide a **reliable, performant, documented API**.

## Hard constraints

| # | Constraint |
| --- | --- |
| C1 | Rooms are managed as **Google Workspace Calendar Resources** |
| C2 | **Two Google APIs** are needed (Admin SDK Directory API + Google Calendar API — see [03](03-google-apis.md)) |
| C3 | The API queries Google and exposes data in a **standardised format** |
| C4 | Must ship with a **Swagger / OpenAPI specification** |
| C5 | **Every API from the class must respect the same interface contract** → interchangeable. Any deviation = incompatible ([02](02-api-contract.md)) |
| C6 | **In-memory cache is mandatory** ([04](04-cache-strategy.md)) |
| C7 | **Do not hardcode the room list** — must work with any Google Workspace resource configuration |
| C8 | Base URL: `https://[your-domain]/api/v1` |

## Non-functional goals

- **Reliability**: keep serving last known data when Google is down / quota exceeded.
- **Performance**: avoid one Calendar call per room per request (quota + latency).
- **Documentation**: Swagger, Postman, install guide, cache/errors/Google-config docs.

## Main use case

A corridor screen polls `GET /api/v1/rooms?building=BAT-A` every N seconds and displays each
room with its status (free / occupied / soon occupied / maintenance), current and next event.
