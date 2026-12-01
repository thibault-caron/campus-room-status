# 08 — Open questions / ambiguities in the brief

To clarify with the teacher or align with the class (the contract must be identical across APIs).

| # | Question | Proposed default |
| --- | --- | --- |
| Q1 | What is the room `code` (`AMPHI-A`, `LAB-INFO-1`)? Not a native Google field. | Derive from a convention: `resourceName` slug, or a code put in the resource's description/`generatedResourceName`, fallback `resourceId`. **Align with the class.** |
| Q2 | How is `maintenance` determined? | Event titled "Maintenance" in progress, or flag in resource description (see [05](05-status-rules.md)) |
| Q3 | `type`: `resourceType` or `resourceCategory`? | `resourceType` (free text like "TP", "Cours magistral"); fallback `resourceCategory` |
| Q4 | `/rooms/{code}` example omits `building` and `floor` — omit or include? | Include them (additive fields rarely break clients) — or follow example strictly; align with class |
| Q5 | `/schedule?end=` inclusive or exclusive? Example `start=23, end=24`. | `end` inclusive (whole day of `end`) — or exclusive; document it |
| Q6 | Are `start`/`end` required on `/schedule`? | Default: today → today; 400 if invalid; cap max range (e.g. 31 days) |
| Q7 | Timezone for "today" (`schedule_today`) | Campus TZ `Europe/Paris` (configurable), output in UTC `Z` |
| Q8 | `/health.status` values other than `healthy`? | `healthy` / `degraded` (serving stale cache) / `unhealthy` (no data) |
| Q9 | `/health.response_time_ms` = what? | Latency of the last Google call (or of this request) — document it |
| Q10 | `filters` echo: include only provided filters? sort/order too? | Only provided filter params (building/type/status/capacity_*), as in example |
| Q11 | Filters case-sensitive? (`?type=tp`) | Case-insensitive match |
| Q12 | Rate limit (429) thresholds? | e.g. 100 req/min/IP, configurable |
| Q13 | Is auth required on our API (API key)? | Not mentioned → public read-only; admin bonus endpoints protected by API key |
| Q14 | Private events on room calendars (no title visible)? | Use `"Réservé"` / `"Occupé"` as title, organizer `null`/empty |
| Q15 | All-day events (`start.date`)? | Treat as occupying the whole local day |
| Q16 | Rooms without `buildingId`? | Return `building: null` or a synthetic "unknown" building |
| Q17 | Do we get access to a real Google Workspace test domain? | If not: build a **mock Google provider** (fixtures) behind the same interface for dev/tests/demo |
