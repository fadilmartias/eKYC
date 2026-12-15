---
paths:
  - "app/infrastructure/database/**"
  - "alembic.ini"
  - "**/migrations/**"
  - "**/*.sql"
---

# FastAPI database: PostgreSQL + SQLAlchemy 2.0 async + Alembic (overlay on general/rules/database.md)

New projects use PostgreSQL with `asyncpg`. Existing projects keep the database they already have.

## Layout

```
alembic.ini
app/infrastructure/database/
  engine.py                    create_async_engine + async_sessionmaker
  base.py                      DeclarativeBase + MetaData(naming_convention=...)
  models/                      ORM models, one module per aggregate
  repositories/                implement application ports
  uow.py                       unit-of-work implementation
  migrations/                  Alembic env.py (async) + versions/
```

## Models (SQLAlchemy 2.0 style only)

- Typed declarative: `Mapped[...]` + `mapped_column(...)`. No legacy `Column` attributes, no `Query` API, no `declarative_base()`.
- Set `MetaData(naming_convention=...)` once so constraints and indexes get deterministic names. Alembic diffs and `DROP CONSTRAINT` depend on it.
- UUIDv7 PKs for new tables: server default `uuidv7()` on PostgreSQL 18, otherwise generate in Python (`uuid.uuid7()` on Python 3.14+, else the `uuid-utils` package). Never `uuid4()` for new PKs.
- Money is `Numeric(p, s)` mapped to `Decimal`. Time is `DateTime(timezone=True)` with UTC values.
- Every FK sets `ondelete=` and `onupdate=` per the general table. `relationship(...)` never uses `cascade="all, delete"` as a default.
- Async code cannot lazy-load. Set `lazy="raise"` on relationships and load explicitly with `selectinload` / `joinedload` in the query that needs them.
- ORM models never leave `infrastructure`. A repository returns domain entities.

## Engine and session

- One `AsyncEngine`, created in the lifespan from settings. Set `pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, and `pool_pre_ping=True`. `await engine.dispose()` on shutdown.
- `async_sessionmaker(engine, expire_on_commit=False)`. Never a module-level `AsyncSession` and never one session shared between concurrent tasks.
- A session lives for one unit of work: opened by the UoW, closed on exit. A read-only dependency may yield a session, but write paths go through the UoW so commit/rollback is in one place.
- Set `statement_timeout` (connect args or `SET LOCAL`) so no query runs unbounded.

## Queries

- Use `select(...)` with `await session.execute(...)`. List endpoints select the columns they need, not the whole entity.
- Every tenant-owned query filters by `tenant_id` from the authenticated principal.
- Unbounded lists use keyset pagination (`WHERE (created_at, id) < (:c, :i) ORDER BY created_at DESC, id DESC LIMIT :n`), not `OFFSET`.
- Dynamic filters and sorts map an allowlisted name to a column object. Never `text()` with interpolated input; raw SQL uses `text()` with bound parameters.
- N+1 and index rules: see "Query performance" at the end of this file.

## Migrations (Alembic)

- `alembic revision --autogenerate -m "<name>"` writes a **draft**. Review it: autogenerate misses renames (shows as drop + add), server defaults, and some constraints. One concern per revision, and no model import side effects.
- `env.py` is async (`run_sync` on the connection), imports `Base.metadata` and sets `compare_type=True`.
- Run as a one-off (compose `migrate` service, deploy job), never at app startup and never on every replica.
- `downgrade` is for local development. Production is forward-only: fix a mistake with a new revision.
- **Destructive or irreversible changes need approval** (drop table/column, type change, data rewrite). Expand/contract as in the general rule.
- Indexes on large tables: `op.create_index(..., postgresql_concurrently=True)` inside `with op.get_context().autocommit_block():`.
- Data backfills are batched and run outside the schema revision. Seeders are a separate dev command.

### Existing database

- Never regenerate or alter existing PKs to conform.
- Baseline once: dump the current schema into the first revision (`0001_baseline`). **Mark it applied on existing databases with `alembic stamp 0001`, without running it.** Only fresh databases run it. Changing a live database's migration state needs approval.
- All later changes are normal revisions.

## Repositories and errors

- Repositories implement ports defined in `application` and map ORM rows to domain entities.
- Map driver errors at this boundary and re-raise with `from`: no row to a not-found domain error; `IntegrityError` by SQLSTATE `23505` (unique) to a conflict, `23503` (FK) and `23514` (check) to the matching domain error. Read the SQLSTATE from the asyncpg exception on `IntegrityError.orig` (verify against the installed versions with an integration test). Business logic never inspects driver errors.

## Transactions and locking

- `application` defines the UoW port, for example `async with uow:` exposing repositories, with `commit()` explicit and rollback on exit when not committed or on error.
- The implementation opens one `AsyncSession` and one transaction per `async with`. Do not call `commit()` inside repositories.
- Lock with `select(...).with_for_update()` (`skip_locked=True` for queue-like claims) or atomic updates (`update(Account).where(Account.id == i, Account.balance >= n).values(balance=Account.balance - n)`, then check `rowcount`). Lock in a consistent order.
- No network calls inside the `async with` block (MUST rule 4). Enqueue jobs after commit.
- Retry only serialization failures (`40001`) and deadlocks (`40P01`), with bounded attempts and backoff, and only when the whole block is idempotent.

## Tests

- Integration tests use a real Postgres from compose. Setup runs `alembic upgrade head` on a fresh database once per session; each test runs in a transaction it rolls back, or truncates what it wrote.
- Test DB-level rules: unique violation maps to the conflict error, FK `RESTRICT` blocks parent deletion, `SET NULL`/`CASCADE` behave as designed, not-null.
- Test race-sensitive paths with concurrent `asyncio.gather` calls on separate sessions (balance, stock, voucher).
- CI smoke: `upgrade head`, then `downgrade base`, then `upgrade head` on an empty database, and `alembic check` to prove models and migrations agree.

## Query performance (MUST rule 13, overlay on general/rules/database.md)

- **Make lazy loading impossible:** `relationship(..., lazy="raise")` on every relationship (already required), and `.options(raiseload("*"))` on queries that load no relations. Then add relations back per query: `selectinload` for collections (one extra `IN` query, no row explosion), `joinedload` only for to-one relations. Never `joinedload` a collection (duplicates rows and forces `.unique()`).
- **Repositories never loop over a query.** Ports expose set methods (`get_many(ids)`, `list_with_items(...)`), and the use case joins in memory with a dict. `await session.get(...)`, `session.refresh(...)`, or `await repo.get(...)` inside a `for`/comprehension fails review.
- `load_only(...)` (or selecting columns) for list queries; `defer(...)` for large text/JSON columns. Counts and flags are `func.count()` / `exists()` subqueries or `group_by` queries in the same statement or one grouped query, not one per row. Lists fetch `limit + 1`.
- **Bulk writes:** `await session.execute(insert(Model), list_of_dicts)` (insertmanyvalues), `insert(...).on_conflict_do_update(...)`, and `update(Model).where(Model.id.in_(ids))`. Never `session.add()`/`commit()` per row in a loop. Very large loads use asyncpg `copy_records_to_table` via `connection.run_sync`/the raw connection.
- **Indexes (declare on the model and mirror in the Alembic revision):** `Index("ix_orders_tenant_status_created", "tenant_id", "status", desc("created_at"))`, `postgresql_where=text("deleted_at IS NULL")` for partial, `postgresql_include=[...]` for covering, `postgresql_using="gin"` for `jsonb`/trigram/full-text, `postgresql_concurrently=True` inside `autocommit_block()` on big tables. PostgreSQL does not index foreign keys: set `index=True` on every FK column. No `func.lower(col)` filter without a matching expression index.
- **Count queries in tests:** a fixture registers `event.listens_for(engine.sync_engine, "before_cursor_execute")` and counts statements. Each list endpoint test runs with 1 and with 25 parents and asserts the same count. The fixture also fails the test when a lazy load is attempted (`lazy="raise"` raises `InvalidRequestError`).
- **Prove it:** `EXPLAIN (ANALYZE, BUFFERS)` on a seeded database of production-like size for every new or changed hot query (render the statement with `str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))`), and paste the plan in the PR.
- **Production:** `pg_stat_statements` enabled (also in the dev compose Postgres), `log_min_duration_statement` set, `statement_timeout` set (see Engine and session). Review the top queries by total time on a schedule, and check `pg_stat_user_indexes` for unused indexes before adding more.
