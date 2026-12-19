# Python + FastAPI Standards

Overlay on `standards/general/CLAUDE.md`. Read that first; this file only adds the Python/FastAPI-idiomatic form.

Toolchain: Python 3.13+ (`requires-python` in `pyproject.toml`), current FastAPI, Pydantic v2, `uv` for dependencies. Check versions against `uv.lock` before using an API.

## Commands

- Install: `uv sync --frozen` (lockfile changes only via `uv add` / `uv lock`)
- Dev (hot reload): `uv run fastapi dev app/main.py`
- Run: `uv run fastapi run app/main.py`
- Worker: `uv run taskiq worker app.delivery.queue.broker:broker`
- Test all: `uv run pytest`
- Test one: `uv run pytest tests/path/test_x.py -k name`
- Migrate: `uv run alembic upgrade head`; new file: `uv run alembic revision --autogenerate -m "<name>"` (review the output, see `rules/database.md`)
- Format / lint / types: `uv run ruff format .` / `uv run ruff check .` / `uv run mypy .`
- Layer check: `uv run lint-imports`
- Audit: `uv run pip-audit`
- OpenAPI export: `uv run python -m app.delivery.http.openapi_export`

## Project layout (clean architecture)

```text
app/main.py                       create_app() factory + lifespan; module-level `app = create_app()`
app/domain/                       entities, value objects, domain errors (no framework imports)
app/application/                  use cases + ports (typing.Protocol)
app/delivery/http/
  deps.py                         Annotated dependency aliases, auth/principal
  middleware.py                   pure ASGI middleware
  error_handlers.py               domain error + validation error -> envelope
  responses.py                    the one success/error envelope helper
  routers/                        one router module per resource
  schemas/                        Pydantic request/response models
  openapi_export.py
app/delivery/queue/               Taskiq broker + task handlers
app/infrastructure/
  config.py                       pydantic-settings -> typed Settings
  database/                       engine, ORM models, repositories, alembic migrations (see rules/database.md)
  ...                             redis, http clients, providers
openapi/internal.json             exported spec, internal APIs
openapi/public.json               exported spec, public APIs
tests/                            mirrors app/
pyproject.toml  uv.lock  alembic.ini  Dockerfile  compose.yaml  .env.example
```

The layout is the expected shape. In an existing project, follow what it already has.

## Dependency rule

- `domain` <- `application` <- `delivery` and `infrastructure`. Inner layers never import outer ones.
- Ports are `typing.Protocol` classes defined where they are consumed, in `application`. `infrastructure` implements them.
- `domain` and `application` import no `fastapi`, `starlette`, `pydantic`, `sqlalchemy`, `redis`, or `taskiq`. Enforce with `import-linter` contracts in `pyproject.toml`, run in CI.
- Domain entities are frozen `@dataclass(slots=True)` or plain classes. Pydantic models belong to `delivery` (schemas) and `infrastructure` (settings).
- Only `app/main.py` and `app/delivery/queue/broker.py` wire concrete types. Wiring goes through `Depends` and the lifespan, never module-level singletons or import-time side effects.

## FastAPI idioms

- **`async def` vs `def`:** an `async def` endpoint or dependency must never block the event loop (no `requests`, sync DB drivers, `time.sleep`, big CPU loops, file I/O). Use async libraries; wrap unavoidable blocking calls in `asyncio.to_thread` or declare the function plain `def` (FastAPI runs it in the threadpool). CPU-heavy work goes to the queue.
- **Dependencies:** declare with `Annotated` and reuse the alias: `CurrentUser = Annotated[Principal, Depends(get_current_principal)]`. Never the old `param = Depends(...)` default form.
- **Lifespan:** startup/shutdown use `lifespan=` (an `asynccontextmanager`), not `@app.on_event`. Create the DB engine, Redis, and the shared `httpx.AsyncClient` there, store them on `app.state`, close them after `yield`.
- **App factory:** `create_app(settings)` builds the app so tests can pass their own settings and overrides.
- **Schemas:** separate `Create`, `Update`, and `Read` models per resource. Request models set `model_config = ConfigDict(extra="forbid")`. Declare the response with the return annotation or `response_model=`, never return an ORM object or a plain `dict`. Reuse `Field(...)`/`Annotated` constraints (`min_length`, `max_length`, `ge`, `le`) instead of validating in the handler.
- **JSON naming:** DB and Python are `snake_case`; the wire is `camelCase` through one shared base model (`alias_generator=to_camel`, `populate_by_name=True`) and `response_model_by_alias` left at its default. Never alias per field. Multi-word query parameters follow the same casing (`Query(alias="nextCursor")`), declared once in shared pagination dependencies.
- **Router config:** a router sets `prefix`, `tags`, and `dependencies` once. Routes set `status_code` explicitly (`201` on create, `204` with no body). Generate stable `operation_id` values with `generate_unique_id_function`.
- **Middleware:** write pure ASGI middleware. Do not use `BaseHTTPMiddleware` (it breaks `contextvars` propagation and streaming). Register the request-ID middleware and exception logging first. The request-ID middleware creates `req_` + UUIDv7 (general `api-errors.md`), stores it in a `ContextVar`, and `responses.py` reads it for `meta.requestId`. A rejection made inside middleware (`413`, `429`) renders the same envelope through `responses.py`.
- **Request-scoped state** (request ID, principal) lives in `contextvars.ContextVar` or `request.state`, never in module globals.
- **`BackgroundTasks`** only for trivial, loss-tolerant work after the response (a metric, a cache warm). Anything that must happen goes to the queue.

## General MUST rules, in Python terms

- Authorization (rule 1): `get_current_principal` dependency builds the principal; use cases check ownership/tenant from it, never from the body or path alone. Deny by default: every router is mounted with an auth dependency, public routers are explicit (`public_router`).
- Money (rule 2): `decimal.Decimal` or integer minor units. Never `float`. Pydantic serializes `Decimal` as a string.
- Transactions (rule 3, 4): `application` defines a unit-of-work port, `infrastructure` implements it over `AsyncSession`. Lock rows (`with_for_update()`) or use atomic updates and unique constraints. No network calls inside the transaction.
- Thin handlers (rule 6): validate (Pydantic does it), call one use case, map the result. No business logic, no queries.
- Mass assignment (rule 7): request schemas, domain entities, and ORM models are three different types. Never `Model(**body.model_dump())`; map named fields explicitly.
- Long-lived processes (rule 9): no request state at module level. A mutable default or cache shared across requests is a bug. `@lru_cache` only for immutable, tenant-independent values (the `Settings` object).
- Config (general SHOULD): `pydantic-settings` `BaseSettings` in `infrastructure/config.py`, validated at startup. Nothing else reads `os.environ`. Secrets are `SecretStr`.
- Translatable text (rule 10): validation errors are re-rendered by our `RequestValidationError` handler from error `type` + `loc` into localized messages, never FastAPI's default English text.
- User-facing errors (rule 14): those re-rendered messages are plain language and name a field by its label, never its `loc` path. Never return `str(exc)` to a client.
- Database: PostgreSQL for new projects (existing projects keep theirs). SQLAlchemy 2.0 async + Alembic. See `rules/database.md`.
- Docker (rule 11): see `rules/docker.md`.
- Queries (rule 13): `lazy="raise"` on every relationship, explicit `selectinload`/`joinedload`, set methods on repositories, bulk writes, an index per FK and per query, proved with a query-count test and `EXPLAIN`. See `rules/database.md`.
- Strict types (rule 12): `mypy --strict` (or pyright strict) set in `pyproject.toml`, no `Any` without a comment (ruff `ANN401`). One shared `RequestModel` base sets `ConfigDict(extra="forbid", strict=True)` so `"5"` is not an `int` and `1` is not a `bool`; a test covers each money/ID/date field, because Pydantic still parses the string form of `UUID`, `datetime`, and `Decimal` from JSON. Query, path, and form values arrive as text: the declared type coerces them at that single boundary, and nowhere else. Compare with `is None` / `is not None`, never `== None` or `== True` (ruff `E711`, `E712`); no truthiness check on a value that can legitimately be `0`, `""`, or `[]`.

## Conventions (SHOULD)

- What's New (`general/rules/changelog.md`): entries in `changelog.json`, validated at startup by a Pydantic model with `extra="forbid"` (newest first, keys only). Texts come from the same localization as validation errors. The OpenAPI `info.version` is the first entry's `version`. A pytest check covers every locale.
- Full type hints (rule 12 above; existing projects ratchet the strictness up). `X | None`, not `Optional[X]`. `StrEnum` for finite states.
- Ruff handles formatting and linting (include `E,F,I,B,UP,S,ASYNC,RUF`). No `# noqa` or `# type: ignore` without a reason and a code.
- Errors: domain errors subclass one `DomainError` base carrying a stable `UPPER_SNAKE_CASE` `type` and the numeric `code` (HTTP status + 3-digit sequence, `404001`). One `add_exception_handler(DomainError, ...)` maps them to status, `error.type`, `error.code`, localized message, and log level. `RequestValidationError` (422) is rebuilt into `error.details` (camelCase field name -> list of localized messages, from the error `loc` and `type`), and an unexpected `Exception` becomes a 500 with a safe message. `HTTPException` is only for the delivery layer. Raise with `raise X from err` to keep the cause. No bare `except:`, no `except Exception: pass`.
- Success and error envelopes (`data`, `meta.requestId`, `meta.timestamp`, pagination in `meta`, `error.{code,type,message,details}`) follow `general/rules/api-errors.md`, built only by `responses.py`.
- Pagination: `limit: Annotated[int, Query(ge=1, le=100)] = 20`. Filter and sort fields come from an allowlist (`Literal` or `StrEnum`).
- Outbound HTTP uses one shared `httpx.AsyncClient` with explicit `timeout=httpx.Timeout(...)`, created in the lifespan. Never a new client per request. Retry only transient errors, bounded.
- Concurrency: every task has an owner and handled errors; use `asyncio.TaskGroup`. No fire-and-forget `asyncio.create_task` in handlers (the loop only keeps a weak reference): enqueue instead.
- Logging: structured JSON (`structlog` or stdlib `logging` with a JSON formatter); the request ID is bound through a `ContextVar` and passed to jobs and outbound calls. No `print`.
- Security (auth, body limits, CORS, headers, rate limiting, uploads, supply chain): `rules/security.md`. Performance (event loop, pools, cache): `rules/performance.md`.

## Queue: Redis + Taskiq

- Taskiq is the default async-native queue. A project already on Celery or ARQ keeps it and follows the same rules.
- Task names are constants. Arguments are IDs and plain values, not ORM objects or large payloads.
- Every task sets a timeout, retry count with backoff, and a queue. Idempotency uses a task/deduplication key plus a DB unique constraint for critical work. Tasks are safe to run twice.
- Enqueue after the DB transaction commits. Use an outbox for work that must not be lost.
- The worker is its own container and shuts down gracefully. It builds its resources (DB, clients) in a worker startup hook, not at import.
- Scheduled jobs (including the 00:00 temp-file cleanup) are Taskiq schedules in a single scheduler container.

## OpenAPI (code first, contract checked)

- FastAPI generates the spec from routers and schemas. `public` routers (`include_in_schema` only on public routes, or a separate sub-app) produce `openapi/public.json`; everything else `openapi/internal.json`. Both exports are committed.
- A change to either exported file is a contract change: get approval if it is breaking (removed or renamed field, error type/code, route, status).
- CI regenerates both and runs `git diff --exit-code openapi/`. `test_openapi.py` asserts the route table (method + path) matches the export and that every non-public route has the auth dependency.

## Stack rules (auto-loaded by path)

`rules/`: `database.md`, `docker.md`, `testing.md`, `security.md`, `performance.md`.
