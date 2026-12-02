# Step 4 Notes

Interface (app/providers/base.py):
- Provider has three async methods: list_buildings, list_rooms, and list_events(calendar_ids, start, end). Every requested calendar comes back in the result, with an empty list if it has no events.
- ProviderError says which Google API failed (admin or calendar), so /health can report each API's connection separately.
- create_provider(settings) picks the provider from GOOGLE_PROVIDER. google raises "not implemented" until step 10.
- app/domain/models.py adds the internal Building and Room. A room keeps its calendar_id (Google's resourceEmail) to fetch its events.

Converting Google's JSON (app/providers/google_format.py). The mock now uses this code, and the real provider will reuse it in step 10:
- Rooms:
  - code = resourceName, and name = the first line of userVisibleDescription, falling back to the code.
  - type = resourceType, falling back to resourceCategory.
  - A missing building, floor or capacity becomes null, null or 0.
  - A resource with no name or email is skipped and logged. On duplicate codes, the smallest resourceId wins, with a warning.
- Buildings: the address becomes one line, "10 rue de l'Innovation, 69000 Lyon".
- Events: each event's time and its timezone offset are converted correctly, and all-day events cover the local day. Private or untitled events become "Réservé". Cancelled events, and events the room itself declined, are flagged so the status rules ignore them.

Mock provider (app/providers/mock_provider.py and fixtures/*.json):
- 8 rooms in 2 buildings, plus BOX-01 with no building, to show the building: null case.
- On the day the server starts, the events are a scripted scenario timed relative to the startup time, so every status is visible right away. Rooms then change status naturally as time passes, which suits a live demo. Restarting the server resets it.

| Room       | Status at startup                                    |
|------------|------------------------------------------------------|
| AMPHI-A    | occupied, next course later                          |
| LAB-INFO-1 | upcoming (TP starts in 20 min)                       |
| LAB-INFO-2 | occupied by back-to-back TPs (group 1, then group 2) |
| SALLE-A101 | maintenance                                          |
| AMPHI-B    | available, conference in 3 h                         |
| SALLE-B101 | occupied by a private event ("Réservé")              |
| SALLE-B102 | available: its only events are cancelled or declined |
| BOX-01     | available, never booked                              |

- On other weekdays, there's a regular timetable of four slots per day, with about a third left free. Weekends are empty.
- Outage simulation: MOCK_FAIL_ADMIN and MOCK_FAIL_CALENDAR make the mock fail like Google would. The switches can also be flipped while the server runs.

! Type of ressource: every calendar resource is exposed as a room, including ones Google categorises as OTHER (bikes, projectors…) if the campus has any. Filtering to CONFERENCE_ROOM?