# Error catalogue

Every error has the same JSON format:

```json
{
  "error": {
    "code": "ROOM_NOT_FOUND",
    "message": "La salle avec le code 'XXX' n'existe pas",
    "timestamp": "2025-01-23T14:30:00Z"
  }
}
```

Use `code` in programs: it is stable. `message` is in French, meant for display, and may change.

The one exception is `GET /health`: when it answers 503, the body keeps the health format.

## Codes

| HTTP | `code` | Message | When |
| --- | --- | --- | --- |
| 400 | `INVALID_PARAMETER` | `Le paramètre '<name>' est invalide : <reason>` | A query parameter has a wrong type or value |
| 400 | `INVALID_DATE_RANGE` | `La date de fin doit être postérieure à la date de début` | `/schedule` with `end` before or equal to `start` |
| 400 | `INVALID_DATE_RANGE` | `La période demandée ne doit pas dépasser 31 jours` | `/schedule` period longer than `SCHEDULE_MAX_DAYS` |
| 404 | `ROOM_NOT_FOUND` | `La salle avec le code '<code>' n'existe pas` | Unknown room code |
| 404 | `NOT_FOUND` | `Ressource introuvable` | Unknown URL |
| 405 | `METHOD_NOT_ALLOWED` | `Méthode HTTP non autorisée` | Any method other than GET: the API is read-only |
| 429 | `RATE_LIMIT_EXCEEDED` | `Trop de requêtes, réessayez dans <n> secondes` | More than `RATE_LIMIT` requests from one IP |
| 500 | `INTERNAL_ERROR` | `Erreur interne du serveur` | Bug in the API. Details are in the server logs only |
| 503 | `GOOGLE_UNAVAILABLE` | `Le service Google est indisponible et aucune donnée en cache n'est disponible` | Google fails and nothing is cached for today. See [cache.md](cache.md#when-google-is-unavailable) |

Any other HTTP error raised by the framework uses the code `HTTP_ERROR`.

## Reasons of `INVALID_PARAMETER`

Only the first invalid parameter is reported.

| Example | Reason |
| --- | --- |
| `/rooms?capacity_min=abc` | `un nombre entier est attendu` |
| `/rooms?capacity_min=-1` | `doit être supérieur ou égal à 0` |
| `/rooms?capacity_min=50&capacity_max=10` | `doit être inférieur ou égal à capacity_max` |
| `/rooms?status=libre` | `valeur attendue parmi 'available', 'occupied', 'upcoming' ou 'maintenance'` |
| `/rooms?building=` | `ne doit pas être vide` |
| `/rooms/AMPHI-A/schedule?start=23-01-2025` | `une date au format AAAA-MM-JJ est attendue` |

These are not errors: an unknown `building` or `type` returns an empty list with 200, and unknown
parameters are ignored.

## Advice for clients

| Code | What to do |
| --- | --- |
| 400, 404, 405 | Fix the request. Repeating it gives the same result |
| 429 | Wait for the number of seconds in the `Retry-After` header |
| 500, 503 | Keep the last displayed data and retry later, for example after 30 seconds |

To see a 429, start the server with `RATE_LIMIT=5/minute uv run uvicorn app.main:app` and send six
requests to `/api/v1/rooms`.
