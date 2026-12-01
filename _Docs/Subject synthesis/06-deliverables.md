# 06 — Deliverables, evaluation, skills

## Documentation to provide (kept up to date in the repo)

- [ ] **Swagger** (OpenAPI spec)
- [ ] **Installation documentation** (project / environment)
- [ ] **Postman collection**
- [ ] **How it works** documentation:
  - [ ] Caching (Mise en cache)
  - [ ] List of errors and associated messages
  - [ ] Google APIs configuration
- [ ] **`.env.example`** file

## Code deliverable

- GitHub repo: `https://github.com/prenom-nom/campus-room-status`
- Required endpoints (`/api/v1`): `GET /buildings`, `GET /rooms`, `GET /rooms/{code}`,
  `GET /rooms/{code}/schedule`, `GET /health`.
- Mandatory in-memory cache with degraded mode.
- No hardcoded rooms.

## Evaluation — presentation with slides

Slides must contain:

- Problems encountered and solutions found.
- Explanation of implemented features + **live demo via Postman**.

## Targeted skills (Compétences visées)

- Analyse needs and mock up an application
- Define the software architecture of an application
- Install and configure the work environment
- Develop business components
- Design and set up a **relational database**
- Develop **SQL and NoSQL** data-access components
- Prepare and run **test plans**

> The DB / SQL / NoSQL skills are not required by the core endpoints (Google is the source of
> truth + in-memory cache). They map naturally onto the bonus features: occupancy history for
> analytics (SQL), webhooks subscriptions, closures (SQL), optional Redis cache (NoSQL).
> Tests: unit tests on status rules/filters/cache, integration tests with mocked Google.
