# 13 — Alternative tech stack: Java (Spring Boot)

## Stack
| Concern | Choice | Notes |
|---|---|---|
| Language / JDK | **Java 21 LTS** (or 25 LTS) | `record`s for DTOs, **virtual threads** (`spring.threads.virtual.enabled=true`) |
| Framework | **Spring Boot 3** (Spring Web MVC) | Industry standard; alternatives: Quarkus, Micronaut (faster startup, native images) |
| Build | **Gradle** (Kotlin DSL) or **Maven** | |
| OpenAPI / Swagger | **springdoc-openapi** (`springdoc-openapi-starter-webmvc-ui`) | Spec generated from controllers + records; Swagger UI at `/swagger-ui.html`; `@Schema` / `@Operation` for details |
| Validation | **Jakarta Bean Validation** (`spring-boot-starter-validation`): `@Min`, `@Pattern`, enums | Violations → `@RestControllerAdvice` → contract error JSON + 400 |
| JSON | **Jackson** (`SNAKE_CASE` naming strategy, `JavaTimeModule`, `WRITE_DATES_AS_TIMESTAMPS=false`) | `Instant` → `2025-01-23T14:30:00Z` |
| Config | `application.yml` + env vars, `@ConfigurationProperties` (typed, validated) | `.env.example` mapping to env vars |
| Google auth | **google-auth-library-oauth2-http**: `ServiceAccountCredentials.fromStream(...).createScoped(...).createDelegated(adminEmail)` | Official, delegation built in |
| Google APIs | **Official** `google-api-services-admin-directory` + `google-api-services-calendar` | Mature, synchronous — fine with virtual threads; batch requests supported |
| In-memory cache | **Caffeine** (`expireAfterWrite` + **`refreshAfterWrite`** with an async loader) | `refreshAfterWrite` = background refresh, **keeps serving the old value if the refresh fails** → matches the brief's cache behaviour almost exactly |
| Background refresh | `@Scheduled` + `@EnableScheduling` (warm-up via `ApplicationReadyEvent`) | |
| Rate limiting (429) | **Bucket4j** (servlet filter) or Resilience4j RateLimiter | |
| Resilience (Google calls) | **Resilience4j** (retry with backoff, circuit breaker) | Circuit breaker state can feed `/health` |
| Health | **Spring Boot Actuator** (custom `HealthIndicator`s) — but expose the **contract** `/api/v1/health` yourself | |
| Logging | SLF4J + Logback (JSON via logstash-encoder) | |
| Tests | **JUnit 5**, **AssertJ**, **Mockito**, **MockMvc** / `@WebMvcTest`, **WireMock** for Google, `Clock` injection | Inject `java.time.Clock` to freeze time for status rules |
| Quality | Checkstyle / Spotless, SpotBugs, **Lombok** optional (records reduce the need) | |
| DB (bonus) | **PostgreSQL** + **Spring Data JPA** (Hibernate) + **Flyway** | **Testcontainers** for integration tests |
| NoSQL (bonus) | **Spring Data Redis** (or Spring Cache backed by Redis) | |
| Real time (bonus) | `SseEmitter` (SSE) or Spring WebSocket / STOMP | |
| Exports (bonus) | **Apache Commons CSV**, **OpenPDF** / iText | |
| Containers | Multi-stage Docker (`eclipse-temurin:21-jre`) or `./gradlew bootBuildImage` (Buildpacks), optional GraalVM native image | |

## Architecture sketch
```
src/main/java/.../campusroom/
  CampusRoomApplication.java
  config/          # GoogleConfig (credentials, clients), CacheConfig, OpenApiConfig, AppProperties
  api/v1/          # BuildingController, RoomController, HealthController
  api/dto/         # records: EventDto, RoomDto, BuildingDto, ErrorResponse...
  api/error/       # ApiException, GlobalExceptionHandler (@RestControllerAdvice)
  domain/          # Room, Building, Event, RoomStatus enum, StatusCalculator (pure)
  provider/        # RoomDataProvider interface, GoogleWorkspaceProvider, MockProvider (@Profile("mock"))
  cache/           # RoomCatalogCache, EventCache (Caffeine), SyncState (last_sync, connected flags)
  service/         # RoomQueryService (filters, sort)
src/test/java/...
```
Spring profiles (`mock`, `google`) make it easy to switch providers for demo/tests.

## Advantages
- **Official, very mature Google client libraries**, delegation via `createDelegated()`.
- **Caffeine `refreshAfterWrite`** implements the required behaviour almost for free: refresh in
  the background, keep serving stale data on failure.
- **Very complete ecosystem**: validation, Actuator, Resilience4j, Spring Data, Flyway,
  Testcontainers — every bonus has a standard solution.
- Strong static typing + records → contract DTOs are explicit and safe.
- **Virtual threads** (Java 21+) remove the sync-vs-async question: simple blocking code that scales.
- Architecture (layers, DI, profiles) is very "by the book" → easy to justify in the presentation;
  widely taught and used in companies, good for your CV.
- Best tooling for testing (JUnit 5, Mockito, MockMvc, Testcontainers) → covers the "test plans" skill well.

## Drawbacks
- **Verbose**: more files and code than FastAPI (records + Lombok help).
- **Spring "magic"** (auto-configuration, annotations) can be hard to debug if you're new to it.
- **Heavy runtime**: JVM startup of a few seconds, ~200–400 MB RAM, bigger Docker image
  (native image via GraalVM fixes it but adds build complexity).
- Build tooling (Gradle/Maven) adds a learning curve and slower feedback than a Python reload.
- Swagger is generated, but you'll still add `@Schema`/`@Operation` annotations for good docs
  (examples, nullable fields, enum values).
