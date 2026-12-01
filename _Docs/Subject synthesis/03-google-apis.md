# 03 — Google APIs

The brief says "two Google APIs are needed, find out which". Its knowledge base answers it:

| Need | API | Key endpoints |
| --- | --- | --- |
| Rooms + metadata, buildings | **Admin SDK Directory API** (`admin/directory_v1`) | `resources.calendars.list`, `resources.buildings.list` |
| Events + availability | **Google Calendar API** (`calendar/v3`) | `events.list`, `freebusy.query` |

## Authentication

- **Service account** (JSON key) + **domain-wide delegation** (DWD).
- The service account **impersonates a Workspace admin** (`subject=admin@domain`) — the Admin
  SDK Directory API requires an admin identity.
- Scopes (read-only is enough):
  - `https://www.googleapis.com/auth/admin.directory.resource.calendar.readonly`
  - `https://www.googleapis.com/auth/calendar.readonly`
- Setup steps (to document in "Configuration des APIs Google"):
  1. Google Cloud project → enable **Admin SDK API** and **Google Calendar API**.
  2. Create a service account, generate a JSON key.
  3. Workspace Admin console → Security → API controls → **Domain-wide delegation** → add the
     service account client ID with the scopes above.
  4. Set env vars: key path / JSON, admin email to impersonate, customer id (`my_customer`).

## Admin SDK — `resources.calendars` (rooms)

`GET https://admin.googleapis.com/admin/directory/v1/customer/{customer}/resources/calendars`
(`customer=my_customer`, paginated with `pageToken`, `maxResults` ≤ 500)

Useful fields → mapping to our contract:

| Google field | Our field | Notes |
| --- | --- | --- |
| `resourceId` | `code`? | stable unique id (see open questions) |
| `resourceName` | `name` | brief: "Liste des salles : resourceName, resourceEmail" |
| `resourceEmail` | (internal) calendar id | **used as `calendarId`** for Calendar API |
| `capacity` | `capacity` | int |
| `resourceType` / `resourceCategory` | `type` | brief allows either; `resourceCategory` is an enum (`CONFERENCE_ROOM`, `OTHER`…), `resourceType` is free text (e.g. "TP") → prefer `resourceType` |
| `buildingId` | `building.id` | links to `resources.buildings` |
| `floorName` | `floor` | |
| `floorSection` | — | optional |
| `resourceDescription` / `userVisibleDescription` | — | could carry a maintenance flag |
| `generatedResourceName` | — | e.g. "BAT-A-1-Amphithéâtre A (150)" |
| `featureInstances` | — | equipment (bonus: search) |

## Admin SDK — `resources.buildings`

`GET .../customer/{customer}/resources/buildings`

| Google field | Our field |
| --- | --- |
| `buildingId` | `id` |
| `buildingName` | `name` |
| `address` (`addressLines[]`, `locality`, `postalCode`…) | `address` (flatten to one string) |
| `floorNames[]` | `floors` |
| `description`, `coordinates` | — |

## Calendar API — events

`GET https://www.googleapis.com/calendar/v3/calendars/{resourceEmail}/events`

- Params: `timeMin`, `timeMax`, `singleEvents=true` (expand recurrences), `orderBy=startTime`,
  `timeZone`, `maxResults`.
- Fields used: `summary` → `title`, `start.dateTime`/`end.dateTime` (or `start.date` for all-day),
  `organizer.displayName` / `organizer.email` → `organizer`, `status` (skip `cancelled`),
  `attendees[]` (the room's own response — skip if `declined`).
- Gives titles & organizers (FreeBusy does not) → needed for `current_event`, `next_event`,
  `schedule_today`, `/schedule`.
- Requires the impersonated user to have read access to the resource calendars (admins do).

## Calendar API — FreeBusy

`POST https://www.googleapis.com/calendar/v3/freeBusy`

```json
{ "timeMin": "...", "timeMax": "...", "items": [{ "id": "room1@resource.calendar.google.com" }, ...] }
```

- **Batch: many calendars in one call** → cheap way to compute statuses for all rooms
  (avoids N calls on `/rooms`). Returns only busy intervals (no titles).
- Limit: ~50 calendars per request (`calendarExpansionMax`) → chunk if more rooms.

## Quotas

Calendar & Admin SDK have per-minute / per-user quotas → cache is mandatory (see [04](04-cache-strategy.md)).
Handle `403 rateLimitExceeded` / `429` with exponential backoff.

## Reference links (from the brief)

- Admin SDK Resources Calendars: <https://developers.google.com/admin-sdk/directory/reference/rest/v1/resources.calendars>
- Calendar API overview: <https://developers.google.com/calendar/api/guides/overview>
- Manage events: <https://developers.google.com/calendar/api/guides/create-events>
- FreeBusy: <https://developers.google.com/calendar/api/v3/reference/freebusy>
- Service accounts: <https://developers.google.com/identity/protocols/oauth2/service-account>
- Domain-wide delegation: <https://developers.google.com/admin-sdk/directory/v1/guides/delegation>
- OpenAPI spec: <https://swagger.io/specification/>
- REST best practices: <https://restfulapi.net/>
- HTTP status codes: <https://developer.mozilla.org/fr/docs/Web/HTTP/Status>
- Dockerfile best practices: <https://docs.docker.com/develop/develop-images/dockerfile_best-practices/>
- Docker Compose: <https://docs.docker.com/compose/>
