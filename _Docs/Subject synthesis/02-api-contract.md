# 02 — API interface contract (MANDATORY)

> **IMPORTANT** (from the brief): this contract is imposed on the whole class. JVSI build their UI
> on this format. **Any deviation makes the API incompatible.** Keep field names, nesting,
> types and casing exactly as below.

**Base URL:** `https://[your-domain]/api/v1`
**Dates:** ISO 8601 UTC with `Z` (e.g. `2025-01-23T14:30:00Z`); period params are `YYYY-MM-DD`.
Every response (except `/schedule` and `/health`) carries a top-level `timestamp`.

---

## Shared objects

### `Event`

```json
{
  "title": "Cours Architecture Logicielle",
  "start": "2025-01-23T14:00:00Z",
  "end": "2025-01-23T16:00:00Z",
  "organizer": "M. Dupont"
}
```

| Field | Type | Notes |
| --- | --- | --- |
| title | string | Calendar event summary |
| start | string (date-time, UTC) | |
| end | string (date-time, UTC) | |
| organizer | string | Display name (fallback: email) |

### `Status` enum

`available` · `occupied` · `upcoming` · `maintenance` (see [05](05-status-rules.md))

### `BuildingRef`

```json
{ "id": "BAT-A", "name": "Bâtiment A - Informatique" }
```

---

## 1. `GET /buildings` — list buildings

```json
{
  "timestamp": "2025-01-23T14:30:00Z",
  "buildings": [
    {
      "id": "BAT-A",
      "name": "Bâtiment A - Informatique",
      "address": "10 rue de l'Innovation",
      "floors": ["RDC", "1", "2"]
    },
    {
      "id": "BAT-B",
      "name": "Bâtiment B - Général",
      "address": "12 rue de l'Innovation",
      "floors": ["RDC", "1"]
    }
  ]
}
```

| Field | Type |
| --- | --- |
| buildings[].id | string |
| buildings[].name | string |
| buildings[].address | string (single line) |
| buildings[].floors | string[] (e.g. `"RDC"`, `"1"`) |

---

## 2. `GET /rooms` — rooms with current status

### Query parameters (all optional)

| Param | Type | Description | Example |
| --- | --- | --- | --- |
| building | string | Filter by building id | `?building=BAT-A` |
| type | string | Filter by room type | `?type=TP` |
| status | string | Filter by status | `?status=available` |
| capacity_min | int | Minimum capacity | `?capacity_min=20` |
| capacity_max | int | Maximum capacity | `?capacity_max=50` |
| sort | string | Sort field: `name`, `capacity`, `status` | `?sort=capacity` |
| order | string | `asc`, `desc` | `?order=desc` |

Examples:

```text
GET /rooms?building=BAT-A&status=available
GET /rooms?type=TP&capacity_min=20&sort=capacity&order=asc
GET /rooms?status=available&sort=name
```

Invalid values (unknown status/sort/order, non-int capacity, min > max…) → **400**.

### Response

```json
{
  "timestamp": "2025-01-23T14:30:00Z",
  "filters": { "building": "BAT-A", "status": "available" },
  "count": 2,
  "rooms": [
    {
      "code": "AMPHI-A",
      "name": "Amphithéâtre A",
      "building": { "id": "BAT-A", "name": "Bâtiment A - Informatique" },
      "floor": "1",
      "capacity": 150,
      "type": "Cours magistral",
      "status": "occupied",
      "current_event": {
        "title": "Cours Architecture Logicielle",
        "start": "2025-01-23T14:00:00Z",
        "end": "2025-01-23T16:00:00Z",
        "organizer": "M. Dupont"
      },
      "next_event": {
        "title": "Cours Base de données",
        "start": "2025-01-23T16:30:00Z",
        "end": "2025-01-23T18:30:00Z",
        "organizer": "Mme Martin"
      }
    },
    {
      "code": "LAB-INFO-1",
      "name": "Laboratoire Informatique 1",
      "building": { "id": "BAT-A", "name": "Bâtiment A - Informatique" },
      "floor": "2",
      "capacity": 30,
      "type": "TP",
      "status": "available",
      "current_event": null,
      "next_event": {
        "title": "TP DevOps",
        "start": "2025-01-23T16:00:00Z",
        "end": "2025-01-23T18:00:00Z",
        "organizer": "M. Bernard"
      }
    }
  ]
}
```

| Field | Type | Notes |
| --- | --- | --- |
| filters | object | Echo of the filters actually applied (only those provided) |
| count | int | `rooms.length` |
| rooms[].code | string | Room identifier = Google `resourceName`, used in `/rooms/{code}` ([08 — Q1](08-open-questions.md#q1--room-code)) |
| rooms[].name | string | |
| rooms[].building | BuildingRef | |
| rooms[].floor | string | |
| rooms[].capacity | int | |
| rooms[].type | string | |
| rooms[].status | Status | |
| rooms[].current_event | Event \| null | `null` when free |
| rooms[].next_event | Event \| null | presumably `null` if nothing upcoming (see [08](08-open-questions.md)) |

---

## 3. `GET /rooms/{code}` — room detail

```json
{
  "timestamp": "2025-01-23T14:30:00Z",
  "room": {
    "code": "AMPHI-A",
    "name": "Amphithéâtre A",
    "capacity": 150,
    "type": "Cours magistral",
    "status": "occupied",
    "current_event": { "...": "Event" },
    "next_event": { "...": "Event" },
    "schedule_today": [
      {
        "title": "Cours Architecture Logicielle",
        "start": "2025-01-23T14:00:00Z",
        "end": "2025-01-23T16:00:00Z",
        "organizer": "M. Dupont"
      },
      {
        "title": "Cours Base de données",
        "start": "2025-01-23T16:30:00Z",
        "end": "2025-01-23T18:30:00Z",
        "organizer": "Mme Martin"
      }
    ]
  }
}
```

- `schedule_today`: Event[] of the current day (campus local day), chronological.
- The example omits `building` and `floor`. **We include them**, with the same shape as in `/rooms` ([08 — Q4](08-open-questions.md)).
- Unknown code → **404** `ROOM_NOT_FOUND`.

---

## 4. `GET /rooms/{code}/schedule?start=YYYY-MM-DD&end=YYYY-MM-DD` — room planning

```json
{
  "room_code": "AMPHI-A",
  "period": { "start": "2025-01-23", "end": "2025-01-24" },
  "events": [
    {
      "title": "Cours Architecture Logicielle",
      "start": "2025-01-23T14:00:00Z",
      "end": "2025-01-23T16:00:00Z",
      "organizer": "M. Dupont"
    }
  ]
}
```

- No top-level `timestamp` in the example.
- Bad / missing dates, `end < start` → **400**. Unknown room → **404**.
- `end` is **exclusive** (half-open `[start, end)`); `end <= start` → 400. See [08 — Q5](08-open-questions.md#q5--intervals-are-half-open).

---

## 5. `GET /health` — monitoring

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "google_admin_api_connected": true,
  "google_calendar_api_connected": true,
  "last_sync": "2025-01-23T14:29:00Z",
  "response_time_ms": 45
}
```

| Field | Type | Notes |
| --- | --- | --- |
| status | string | `healthy` (suggest `degraded` / `unhealthy` otherwise) |
| version | string | app version (semver) |
| google_admin_api_connected | bool | **must become `false` when Google Admin is unreachable** (cache degraded mode) |
| google_calendar_api_connected | bool | same for Calendar |
| last_sync | date-time | last successful refresh from Google |
| response_time_ms | int | e.g. latency of last Google call / of this request |

---

## Standard error codes (non-exhaustive)

| HTTP | Meaning |
| --- | --- |
| 200 | Success |
| 400 | Invalid parameters |
| 404 | Room not found |
| 429 | Rate limit reached |
| 500 | Server error |
| 503 | Google service unavailable (only when **no** cached data is available — otherwise serve stale cache) |

### Error format

```json
{
  "error": {
    "code": "ROOM_NOT_FOUND",
    "message": "La salle avec le code 'XXX' n'existe pas",
    "timestamp": "2025-01-23T14:30:00Z"
  }
}
```

Only `ROOM_NOT_FOUND` is named in the brief. Proposed catalogue (to document in the error doc):

| HTTP | code | message (FR, to match the example) |
| --- | --- | --- |
| 400 | `INVALID_PARAMETER` | `Le paramètre '{name}' est invalide : {reason}` |
| 400 | `INVALID_DATE_RANGE` | `La date de fin doit être postérieure à la date de début` |
| 404 | `ROOM_NOT_FOUND` | `La salle avec le code '{code}' n'existe pas` |
| 404 | `NOT_FOUND` | `Ressource introuvable` (unknown route) |
| 429 | `RATE_LIMIT_EXCEEDED` | `Trop de requêtes, réessayez dans {n} secondes` |
| 500 | `INTERNAL_ERROR` | `Erreur interne du serveur` |
| 503 | `GOOGLE_UNAVAILABLE` | `Le service Google est indisponible et aucune donnée en cache n'est disponible` |

> Worth aligning these codes with the rest of the class, since the contract must be shared.
