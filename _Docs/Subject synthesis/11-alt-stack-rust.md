# 11 — Alternative tech stack: Rust

## Stack

| Concern | Choice | Notes |
| --- | --- | --- |
| Language | **Rust** (stable, edition 2021/2024) | |
| Async runtime | **tokio** | |
| Web framework | **axum** (on tower / hyper) | Ergonomic extractors (`Query<T>`, `Path<T>`, `State<T>`) |
| Serialization | **serde** + **serde_json** | `#[serde(rename_all = "snake_case")]` for the contract; `Option<T>` → `null` |
| OpenAPI / Swagger | **utoipa** + **utoipa-swagger-ui** (or **aide**) | `#[derive(ToSchema)]`, `#[utoipa::path]` per handler — spec generated from code |
| Validation | serde deserialization (enums for `status`/`sort`/`order`) + **validator** crate | Custom rejection → contract error JSON + 400 |
| Config | **figment** or **config** + **dotenvy** | |
| Google auth | **yup-oauth2** (service account key + `subject` for domain-wide delegation) — or **gcp_auth** | Check that `subject` impersonation is supported by the chosen crate version |
| Google APIs | **reqwest** + hand-written serde structs for the ~5 endpoints used — or the generated **google-apis-rs** crates (`google-admin1_directory`, `google-calendar3`) | No *official* Google SDK for Rust; generated crates are large and their API is verbose → hand-rolled REST is often simpler here |
| In-memory cache | **moka** (async, TTL) or custom `Arc<RwLock<…>>` / **arc-swap** snapshot | Serve-stale-on-error is easiest with a custom snapshot swapped by a background task |
| Background refresh | `tokio::spawn` + `tokio::time::interval` | |
| Rate limiting (429) | **tower_governor** | |
| Dates / timezone | **chrono** + **chrono-tz** (or **jiff**) | |
| Errors | **thiserror** + `impl IntoResponse` for `ApiError` | Single place mapping to `{ error: { code, message, timestamp } }` |
| Logging | **tracing** + **tracing-subscriber**, `tower-http` TraceLayer | |
| Tests | `cargo test`, **axum-test** or `tower::ServiceExt::oneshot`, **wiremock** for Google | Inject a clock trait for status rules |
| Quality | **clippy**, **rustfmt** | |
| DB (bonus) | **PostgreSQL** + **sqlx** (compile-time checked SQL) or SeaORM | |
| NoSQL (bonus) | **redis** / **fred** crate | |
| Real time (bonus) | axum built-in **SSE** (`axum::response::sse`) and **WebSocket** | |
| Containers | Multi-stage Docker (`rust` → `distroless`/`alpine`), **cargo-chef** for layer caching | Final image ~20–30 MB |

## Architecture sketch

```text
src/
  main.rs            # tokio main, router /api/v1, Swagger UI, spawn refresh tasks
  config.rs
  error.rs           # ApiError enum + IntoResponse
  models/            # contract structs (Serialize + ToSchema)
  google/
    mod.rs           # trait RoomDataProvider (async_trait or native async fn in traits)
    workspace.rs     # reqwest + yup-oauth2
    mock.rs
  cache.rs           # snapshots + last_sync + connected flags
  status.rs          # pure status rules (unit tests)
  routes/            # buildings.rs, rooms.rs, health.rs
```

## Advantages

- **Performance & footprint**: tiny memory use, very low latency, small Docker image, single
  static binary — ideal for a long-running cache server.
- **Correctness**: the type system catches lots of bugs at compile time (`Option` for nullable
  `current_event`, enums for statuses, exhaustive `match`); "if it compiles, it mostly works".
- Concurrency without data races — the shared cache + background refresh is safe by construction.
- serde makes matching the exact JSON contract very precise.
- Strong, differentiating presentation material ("problems encountered" will be plentiful 😉).

## Drawbacks

- **No official Google SDK** → auth (JWT + delegation) and API calls are more manual; the
  generated crates are heavy and less documented. Biggest risk for this project.
- **Steep learning curve** (ownership, lifetimes, async + `Send`/`Sync`, trait objects) →
  much slower development if you're not already fluent.
- Long compile times; slower iteration loop.
- OpenAPI via utoipa requires annotating every handler and schema (more ceremony than FastAPI).
- Smaller ecosystem for "boring" bonus features (PDF export, analytics) than Python/TS.
- Harder for classmates/teachers to read or help with.
