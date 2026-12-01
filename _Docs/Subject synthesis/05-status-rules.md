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
- Back-to-back events: at `end` exactly, the room is no longer occupied by that event.
- Make the 30-min threshold configurable (`UPCOMING_THRESHOLD_MINUTES=30`).

## `maintenance` — options (to decide)

1. A current event whose title matches a keyword (`maintenance`, `travaux`…). Simple, driven
   from Google Calendar — admins just book the room with a "Maintenance" event.
2. A marker in the resource metadata (`resourceDescription` / `userVisibleDescription`
   containing e.g. `[MAINTENANCE]`, or a feature instance).
3. Admin closure endpoint (bonus "Gestion des fermetures") stored locally (DB).

Recommended: 1 + 2 (no extra storage needed), 3 if doing the bonus.
