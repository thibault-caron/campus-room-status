# 05 — Room status rules

| Status | Description (brief) | Proposed rule |
| --- | --- | --- |
| `available` | Free | No current event and no event starting within 30 min |
| `occupied` | Occupied (class/meeting in progress) | `event.start <= now < event.end` |
| `upcoming` | Free but occupation imminent (**< 30 min**) | No current event, and `next_event.start - now < 30 min` |
| `maintenance` | Under maintenance | **Not defined by the brief** — see options below |

Priority: `maintenance` > `occupied` > `upcoming` > `available`.

## `current_event` / `next_event`

- `current_event`: event covering `now`, else `null`.
- `next_event`: first event with `start > now` (or `>= current_event.end`), else `null`.
- Ignore cancelled events and events the room has declined.
- Back-to-back events: intervals are half-open `[start, end)`; at `end` exactly, the room is no
  longer occupied by that event (see [08 — Q5](08-open-questions.md#q5--intervals-are-half-open)).
- Make the 30-min threshold configurable (`UPCOMING_THRESHOLD_MINUTES=30`).

## `maintenance` — decided

An in-progress event whose title matches `MAINTENANCE_KEYWORDS` (default `maintenance`).
For a whole building, the admin invites all its rooms to one "Maintenance" event. Full rationale
in [08 — Q2](08-open-questions.md#q2--maintenance). An admin closure endpoint (DB) is left for the
"Gestion des fermetures" bonus.
