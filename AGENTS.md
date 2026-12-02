# Campus Room Status — Subject synthesis

Synthesis of the brief *["Campus Room Status.pdf"](<../Campus Room Status.pdf>)* ("La dispo, en direct.").

| File | Content |
|---|---|
| [01-context-and-goals.md](<_Docs/Subject synthesis/01-context-and-goals.md>) | What the project is, who consumes it, constraints |
| [02-api-contract.md](<_Docs/Subject synthesis/02-api-contract.md>) | **Mandatory** interface contract: endpoints, params, JSON shapes, errors |
| [03-google-apis.md](<_Docs/Subject synthesis/03-google-apis.md>) | Google Admin SDK + Calendar API, auth, field mapping |
| [04-cache-strategy.md](<_Docs/Subject synthesis/04-cache-strategy.md>) | Mandatory in-memory cache, TTLs, degraded mode |
| [05-status-rules.md](<_Docs/Subject synthesis/05-status-rules.md>) | How to compute `available` / `occupied` / `upcoming` / `maintenance` |
| [06-deliverables.md](<_Docs/Subject synthesis/06-deliverables.md>) | Docs to ship, presentation, repo, targeted skills |
| [07-bonus-features.md](<_Docs/Subject synthesis/07-bonus-features.md>) | "Pour aller plus loin" optional features |
| [08-open-questions.md](<_Docs/Subject synthesis/08-open-questions.md>) | Ambiguities in the brief and the decisions taken |
| [09-tech-stack-python.md](<_Docs/Subject synthesis/09-tech-stack-python.md>) | Recommended stack: Python + FastAPI |
| [10-alt-stack-typescript.md](<_Docs/Subject synthesis/10-alt-stack-typescript.md>) | Alternative stack: TypeScript (NestJS / Fastify) |
| [11-alt-stack-rust.md](<_Docs/Subject synthesis/11-alt-stack-rust.md>) | Alternative stack: Rust (axum) |
| [12-stack-comparison.md](<_Docs/Subject synthesis/12-stack-comparison.md>) | Pros / cons and scorecard of the 4 stacks |
| [13-alt-stack-java.md](<_Docs/Subject synthesis/13-alt-stack-java.md>) | Alternative stack: Java (Spring Boot) |
| [14-development-plan.md](<_Docs/Subject synthesis/14-development-plan.md>) | Step-by-step development plan (one commit per step) |

## One-paragraph summary

Build a **read-only REST API** (`/api/v1`) that exposes the real-time availability of
campus rooms. Rooms are **Google Workspace Calendar Resources**: list/metadata come from the
**Admin SDK Directory API**, events/availability from the **Google Calendar API**, accessed
through a **service account with domain-wide delegation**. The API is consumed by
"airport-style" corridor screens built by the JVSI class, so the **JSON contract is fixed and
shared by the whole class** (APIs must be interchangeable). A **two-level in-memory cache**
(rooms ≥ 1 h, events 1–5 min, background refresh, serve-stale on Google failure) is
**mandatory**. Ship with Swagger, Postman collection, install/ops docs and `.env.example`.
Repo: `https://github.com/prenom-nom/campus-room-status`.
