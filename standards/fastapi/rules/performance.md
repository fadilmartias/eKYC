---
paths:
  - "app/**"
  - "pyproject.toml"
  - "Dockerfile*"
---

# FastAPI performance

Measure before optimizing. A performance change comes with a benchmark or profile (`py-spy`, `pyinstrument`, a `locust`/`k6` run, or `EXPLAIN (ANALYZE, BUFFERS)`) showing the before and after. No speculative tuning.

## Event loop

- A blocked loop stalls every request. Never call blocking I/O or CPU-heavy code inside `async def`. Use async clients (`asyncpg`, `httpx`, `redis.asyncio`), `asyncio.to_thread` for unavoidable blocking calls, and the queue for heavy CPU.
- Plain `def` endpoints run in AnyIO's thread pool (40 threads by default). Do not hide slow sync work there; a saturated pool queues all sync endpoints. Size it deliberately if used heavily (`anyio.to_thread.current_default_thread_limiter().total_tokens`).
- Independent awaits run concurrently with `asyncio.TaskGroup` (never `gather` over one shared `AsyncSession`: a session is not concurrency-safe).
- Run uvicorn with `uvloop` and `httptools` (`fastapi[standard]` / `uvicorn[standard]`).

## Serialization and validation

- Return Pydantic models or typed objects with a `response_model`; FastAPI serializes through Pydantic's Rust core. Do not build a `dict`, then validate it into a model, then dump it again.
- Pydantic v2: `Model.model_validate_json(raw)` for raw JSON instead of `json.loads` + `model_validate`. Create a `TypeAdapter` once at module level, never inside a handler or loop. Use `from_attributes=True` instead of mapping row to dict to model.
- Prefer specific types over `Any`/`dict[str, Any]` for hot payloads; `Annotated` constraints are validated in Rust.
- Large exports stream: `StreamingResponse` over an async generator that reads in batches (`yield_per`/server-side cursor). Never `fetchall()` a large result into memory.
- Compression (gzip/brotli) and static caching belong to the proxy/CDN, not `GZipMiddleware`, except for a standalone deployment.

## Database

- Index real access patterns, keyset pagination, explicit column lists, and eager-loading rules from `database.md` and the general rule. Assert query counts on hot list endpoints to catch N+1.
- Pool math: `(pool_size + max_overflow) x processes x replicas` must stay below PostgreSQL `max_connections` (minus headroom for migrations and admin). Prefer fewer, busier connections.
- Behind **PgBouncer in transaction mode**, asyncpg's named prepared statements break (`prepared statement ... already exists`). Pass `connect_args={"statement_cache_size": 0}` to asyncpg and `prepared_statement_cache_size=0` on the SQLAlchemy URL, or give statements unique names (`prepared_statement_name_func`). Re-verify after upgrading SQLAlchemy or asyncpg. This disables statement reuse, so keep the setting only when PgBouncer requires it.
- Set `statement_timeout`, `idle_in_transaction_session_timeout`, and `lock_timeout`. A request must not be able to hold a connection forever.
- Read-heavy, rarely changing reads use the cache with a TTL (below), not extra queries.

## Cache

- Redis through one shared `redis.asyncio` client with a bounded pool, created in the lifespan. Every cache key includes tenant, user (or role), locale, and the resource version where relevant (general rule). Every entry has a TTL.
- Cache-aside with explicit invalidation on write, or short TTL when staleness is acceptable. Prevent stampedes on hot keys (single-flight lock or jittered TTL).
- In-process caches (`functools.lru_cache`, `cachetools`) only for immutable, tenant-independent data, and always bounded by `maxsize`/`ttl`. With multiple processes each has its own copy.
- HTTP caching is opt-in per route for public, identical-for-everyone `GET`s (`public_cache(...)` in `security.md`). Every other response stays `no-store`.

## Processes and runtime

- Scale with replicas. CPU-bound services size workers to the CPU limit (see `docker.md`). Memory leaks from long-lived workers are contained with `--limit-max-requests` plus a rolling restart, not ignored.
- Outbound calls have timeouts and share one `httpx.AsyncClient` (connection reuse, HTTP/2 only if the upstream supports it). Fan out with a concurrency limit (`asyncio.Semaphore`), never unbounded.
- Startup imports stay light; heavy resources (ML models, large lookup tables) load once in the lifespan, not per request.
- Expose metrics and traces (Prometheus or OpenTelemetry) for latency per route, error rate, DB pool saturation, queue depth, and event-loop lag. The metrics endpoint is internal-only.
