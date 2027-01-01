# Demo guide (Postman, 2 min 45)

Instructions are in English; the lines to say are in French, as suggestions to reword.
The demo is slide 9. Its one message: **Google tombe, les salles restent affichées**.

## The day before

- [ ] `uv sync` works on the computer you will use, and the server starts.
- [ ] Postman: import the 3 files of `postman/`, then select the environment
      **Campus Room Status - local** (top right).
- [ ] Send every request below once. All tests must be green.
- [ ] Rehearse with a timer, at least twice.

## Just before you speak

1. Start the server **at most 5 minutes before your talk**:

   ```bash
   MOCK_CONTROLS=true uv run uvicorn app.main:app
   ```

   Room statuses depend on the start time. LAB-INFO-1 stops being `upcoming` 15 to 20 minutes after
   it, and the demo starts about 7 minutes into the talk.
2. In Postman, open these requests in tabs, in this order:

   | Tab | Collection | Request |
   | --- | --- | --- |
   | 1 | Campus Room Status | Salles > **Toutes les salles** |
   | 2 | Campus Room Status | Salles > **TP d'au moins 20 places, par capacité** |
   | 3 | Campus Room Status | Salles > **Détail d'une salle** |
   | 4 | Campus Room Status | Erreurs > **404 - salle inconnue** |
   | 5 to 9 | mode dégradé | Requests **2** to **6** |

3. Send tab 1 to check that it works.
4. Zoom in (`Ctrl` `+`) until the JSON is readable from the back of the room. Hide the sidebar.
5. Turn off notifications.

## The demo

### 1. Toutes les salles (40 s)

Send tab 1. Scroll slowly and stop on these rooms:

| Room | Show |
| --- | --- |
| `AMPHI-A` | `occupied`, with `current_event` and `next_event` |
| `AMPHI-B` | `available`, `current_event` is `null` |
| `LAB-INFO-1` | `upcoming`: its course starts in less than 30 minutes |
| `SALLE-A101` | `maintenance`, from the title of the event |

> « Voici les 8 salles, avec les quatre statuts. Chaque statut est calculé au moment de la requête.
> Pour un écran de couloir, cet appel suffit. »

If you have time: `SALLE-B101` is a private event, so its title is replaced by `Réservé`.

### 2. Filtres et tri (20 s) - skip this one if you are late

Send tab 2. Point at the URL, then at `filters` and `count: 2`.

> « Je cherche un TP d'au moins 20 places, trié par capacité. L'API rappelle les filtres appliqués.
> Il y a deux résultats : 24 places, puis 30. »

### 3. Détail d'une salle (20 s)

Send tab 3. Scroll to `schedule_today`.

> « Pour une seule salle, j'ai en plus le planning de la journée. »

### 4. Salle inconnue (15 s)

Send tab 4.

> « En cas d'erreur, le format est toujours le même : un code stable pour le programme, et un message
> en français pour l'affichage. »

### 5. Panne de Google (70 s) - the key moment, take your time

| Send | Show | Say |
| --- | --- | --- |
| **2. Calendar tombe en panne** | `status: degraded` | « Je simule une panne de Google Calendar. » |
| **3. L'état devient degraded** | `google_calendar_api_connected: false`, and `last_sync` | « La supervision voit la panne, et l'heure des dernières données. » |
| **4. Les salles restent servies** | **200 OK**, rooms still listed | « Et pourtant, les salles sont toujours là. L'écran de couloir ne voit rien. » |
| **5. Calendar est rétabli** | `status: healthy` | « Google revient. » |
| **6. Retour à la normale** | `last_sync` has moved forward | « Tout repart, sans redémarrer l'API. » |

Pause for a second after request 4: that is the result you want people to remember.

Be clear that it is a simulation:

> « La panne est simulée, car je n'ai pas accès à un vrai domaine Google. Le cache et le mode dégradé,
> eux, sont le vrai code de l'API. »

### Closing line (5 s)

> « Voilà : une API qui répond toujours, même quand Google ne répond plus. Merci, je suis prêt pour
> vos questions. »

Then show slide 10. Its notes contain answers to likely questions.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| `ECONNREFUSED` in Postman | The server is stopped. Start it again: it takes a few seconds |
| `address already in use` | An old server is still running: stop it with `Ctrl` `C` in its terminal |
| 404 on **2. Calendar tombe en panne** | The server was started without `MOCK_CONTROLS=true`. Restart it |
| `{{baseUrl}}` in red | Select the **Campus Room Status - local** environment |
| No room is `upcoming` | The server started too long ago. Restart it, or say that the TP has now started |
| Everything is `degraded` | An outage is still active. Send **5. Calendar est rétabli** |
| 429 | Over 100 requests in a minute. Wait for the time in `Retry-After`, or restart the server |
| Postman does not work | Use Swagger: <http://localhost:8000/docs>. It has the same routes, and `PUT /mock/outage` under **Démo** |

Swagger loads its page from the internet. Without a connection, use the terminal:

```bash
curl http://localhost:8000/api/v1/rooms
curl -X PUT http://localhost:8000/mock/outage -H "Content-Type: application/json" -d '{"calendar": true}'
curl http://localhost:8000/api/v1/health
curl http://localhost:8000/api/v1/rooms
curl -X PUT http://localhost:8000/mock/outage -H "Content-Type: application/json" -d '{}'
```

Do not debug in front of the jury for more than 20 seconds: switch to the fallback and keep talking.

## Questions the demo may raise

- **Comment la panne est-elle simulée ?** Un interrupteur fait échouer le fournisseur simulé, comme
  Google le ferait. Il n'existe que si `MOCK_CONTROLS=true`, et jamais avec le vrai fournisseur Google.
- **Combien de temps tient le cache ?** Jusqu'à la fin du lendemain. Ensuite, l'API répond 503 plutôt
  que d'afficher des salles libres à tort.
- **Et si Google est en panne au démarrage ?** Le cache est vide : `/rooms` répond 503 et `/health` est
  `unhealthy`. L'API se remet seule quand Google revient.
- **En conditions réelles, la panne se voit-elle tout de suite ?** Elle apparaît au prochain
  rafraîchissement, au plus tard environ 2 minutes après. L'interrupteur le déclenche immédiatement,
  pour la démo.
