# 10 — Alternative tech stack: TypeScript (Node.js)

## Stack

| Concern | Choice | Notes |
| --- | --- | --- |
| Runtime | **Node.js 22 LTS** (or Bun) | |
| Language | **TypeScript** (`strict: true`) | |
| Web framework | **NestJS** (structured) — or **Fastify** (lighter) | NestJS: modules, DI, guards, interceptors; good "architecture" story for the presentation |
| OpenAPI / Swagger | **@nestjs/swagger** (decorators) — or **@fastify/swagger** + TypeBox / Zod schemas | Spec generated from code, Swagger UI at `/docs` |
| Validation | **class-validator** + **class-transformer** (Nest) — or **Zod** | Query params → 400 on invalid input |
| Config | **@nestjs/config** + Zod schema (or `dotenv` + Zod) | Typed `.env`, fail-fast at startup |
| Google auth + APIs | **googleapis** (official npm package) with `google.auth.JWT({ keyFile, scopes, subject })` | `google.admin('directory_v1')`, `google.calendar('v3')`; natively async, typed |
| In-memory cache | Custom TTL store (Map + timestamps + shared in-flight Promise) — or **lru-cache** (has `ttl`, `allowStale`, `fetchMethod`) | `lru-cache`'s `fetchMethod` + `allowStale` gives stale-while-revalidate almost for free |
| Background refresh | **@nestjs/schedule** (cron/interval) — or `setInterval` | Warm-up in `onApplicationBootstrap` |
| Rate limiting (429) | **@nestjs/throttler** — or **@fastify/rate-limit** | |
| Dates / timezone | **date-fns** + **date-fns-tz** (or Luxon) | "today" in `Europe/Paris`, output UTC |
| Logging | **pino** (nestjs-pino) | |
| Tests | **Vitest** or **Jest**, **supertest**, fake timers (`vi.useFakeTimers`) | Mock the Google provider |
| Quality | **ESLint** + **Prettier** (or **Biome**) | |
| Package manager | **pnpm** | |
| DB (bonus) | **PostgreSQL** + **Prisma** (or Drizzle / TypeORM) | Migrations included |
| NoSQL (bonus) | **Redis** via **ioredis** | |
| Real time (bonus) | SSE (`@Sse()` in Nest) or **socket.io** / `ws` | |
| Containers | Docker multi-stage (`node:22-alpine`) + Compose | |

## Architecture sketch (NestJS)

```
src/
  main.ts                    # bootstrap, global prefix /api/v1, Swagger, exception filter
  config/                    # env schema
  common/
    errors/                  # ApiException + global filter → { error: { code, message, timestamp } }
    dto/                     # Event, BuildingRef... (Swagger-decorated classes)
  google/
    google.provider.ts       # interface RoomDataProvider
    google-workspace.provider.ts
    mock.provider.ts         # fixtures (dev/demo/tests)
  cache/cache.service.ts     # 2 levels, stale-while-revalidate, connected flags
  buildings/                 # controller + service
  rooms/                     # controller (filters, sort), service, status.ts (pure)
  health/
test/
```

## Advantages

- **Official, actively maintained Google client** (`googleapis`), fully async, with TS types for
  every Google resource.
- **Same language as the front-end world**: you could publish the contract types (DTOs) as an npm
  package / OpenAPI-generated client for the JVSI team (if their screen is web-based).
- Async I/O by default → concurrent Google calls (`Promise.all`) without thinking about threads.
- NestJS gives a clean, layered architecture (modules, DI, guards, interceptors) that's
  easy to explain in the "architecture" part of the presentation.
- Huge ecosystem: rate limiting, scheduling, SSE/WebSocket, Prisma — all first-class.
- `lru-cache` already implements stale-while-revalidate.

## Drawbacks

- **More boilerplate** than FastAPI: DTO classes + decorators for Swagger *and* validation
  (types are erased at runtime, so the schema has to be written in decorators or Zod).
- Risk that the Swagger spec drifts from the real responses if decorators are forgotten
  (`@ApiProperty` on every field).
- Tooling setup overhead (tsconfig, ESLint, build step, ESM/CJS issues, `ts-node` vs `tsx`).
- NestJS has a learning curve (decorators, DI, modules) if you've never used Angular-style frameworks.
- `node_modules` weight; Docker image bigger than Rust.
