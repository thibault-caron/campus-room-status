# 12 — Stack comparison: Python vs TypeScript vs Rust vs Java

Details: [09 Python/FastAPI](09-tech-stack.md) · [10 TypeScript](10-alt-stack-typescript.md) · [11 Rust](11-alt-stack-rust.md) · [13 Java](13-alt-stack-java.md)

## Python + FastAPI

### Advantages

- **Fastest to deliver**: least code for the same endpoints.
- **Swagger generated automatically** from type hints + Pydantic models — always in sync, almost no annotations.
- Pydantic = the contract in code: response models + query validation (→ 400) in one place.
- **Official Google client** (`google-api-python-client` + `google-auth`, delegation via `with_subject`).
- Best ecosystem for the **analytics bonus** (pandas, CSV/PDF export, prediction with scikit-learn).
- Easy to read for teachers / classmates; easy tests (pytest, freezegun).

### Drawbacks

- `google-api-python-client` is **synchronous** → must run calls in a thread pool
  (`asyncio.to_thread`) or use `aiogoogle`; slight friction with FastAPI's async model.
- Dynamic typing: type hints aren't enforced at runtime outside Pydantic (mypy helps).
- Lower raw performance / higher memory than Rust (irrelevant at this scale — the cache does the work).
- Packaging/venv quirks (mitigated by `uv`).

## TypeScript + NestJS / Fastify

### Advantages

- **Official, natively async Google client** (`googleapis`) with full TS types.
- Shares the language with web front-ends → can share contract types / generated client with JVSI.
- Async by default, great for parallel Google calls.
- NestJS imposes a clear layered architecture (good for the "architecture" skill).
- Mature ecosystem for real-time (SSE, socket.io), rate limiting, Prisma.

*### Drawbacks

- **More boilerplate**: Swagger and validation via decorators/Zod (types vanish at runtime).
- Spec can drift if decorators are forgotten.
- Tooling overhead (tsconfig, build, ESM/CJS), NestJS learning curve.
- Heavier `node_modules` / image.

## Rust + axum

### Advantages

- Best performance, lowest memory, tiny single-binary Docker image.
- Strongest compile-time guarantees (enums, `Option`, thread-safe shared cache).
- serde gives exact control of the JSON contract.
- Impressive/differentiating for the presentation.

### Drawbacks

- **No official Google SDK** → manual OAuth/JWT delegation + REST calls (main project risk).
- **Steep learning curve**, slow compile times → slowest to deliver.
- OpenAPI needs explicit annotations (utoipa).
- Thinner ecosystem for analytics/PDF export bonuses; harder for others to review.

## Java + Spring Boot

### Advantages

- **Official, very mature Google client libraries** (delegation via `createDelegated()`).
- **Caffeine `refreshAfterWrite`** gives background refresh + serve-stale-on-failure almost for free.
- Most complete "enterprise" ecosystem: validation, Actuator, Resilience4j, Spring Data JPA,
  Flyway, Testcontainers — every bonus has a standard answer.
- Strong typing with records; virtual threads make the blocking Google client a non-issue.
- Excellent testing tooling (JUnit 5, Mockito, MockMvc, Testcontainers); textbook layered architecture.

### Drawbacks

- Verbose: more code/files than Python or TypeScript.
- Spring auto-configuration "magic" can be hard to debug for beginners.
- Heavy runtime (JVM startup, ~200–400 MB RAM, larger image) unless using GraalVM native.
- Gradle/Maven learning curve, slower edit-run loop.

## Scorecard (1 = weak, 5 = strong, for *this* project)

| Criterion                               | Python / FastAPI | TypeScript / NestJS | Rust / axum |   Java / Spring Boot    |
| --------------------------------------- | :--------------: | :-----------------: | :---------: | :---------------------: |
| Speed of development                    |        5         |          4          |      2      |            3            |
| Google API support (official SDK)       |     4 (sync)     |          5          |      2      |            5            |
| Swagger generation effort               |        5         |          3          |      3      |            4            |
| Contract enforcement (types/validation) |        4         |          4          |      5      |            5            |
| Async / concurrency model               |        3         |          5          |      5      |   4 (virtual threads)   |
| Runtime performance / footprint         |        3         |          3          |      5      | 3 (fast, but heavy RAM) |
| Bonus: analytics / exports              |        5         |          3          |      2      |            4            |
| Bonus: real time (SSE/WS)               |        4         |          5          |      4      |            4            |
| Learning curve (lower = harder)         |        5         |          3          |      1      |            3            |
| Testing ergonomics                      |        5         |          4          |      4      |            5            |
| Docker image size                       |        3         |          3          |      5      |            2            |

## Verdict

- **Python/FastAPI** — default choice: least risk, Swagger for free, best for the analytics bonus.
- **TypeScript/NestJS** — pick if you're more fluent in TS, want natively async Google calls,
  or want to share types with a web-based JVSI front-end.
- **Java/Spring Boot** — strong choice if you already know Spring (or your school teaches it):
  official Google SDKs + Caffeine fit the cache requirements best, and the bonuses (DB, tests,
  resilience) are the most standardised. Costs more code and RAM than Python.
- **Rust/axum** — pick only if you already know Rust well (or explicitly want to learn it and accept
  the schedule risk); the performance gains don't matter at campus scale since the cache absorbs the load.
