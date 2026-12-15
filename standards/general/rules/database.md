# Database rules (principles)

- New primary keys use **UUIDv7** unless there is a justified technical reason. Never migrate existing PKs just to conform.
- Use the language's native naming for code; DB columns are `snake_case`; frontend JSON `camelCase`.
- Use soft deletes where deletion could cause business/data loss (e.g. orders).
- Enforce integrity in the DB, not only in the app: foreign keys, unique, check, not-null.
- Index real query/filter/sort/pagination patterns; don't index every column.
- With soft deletes, uniqueness needs a partial/composite unique index so a deleted row does not block a new one.
- Index foreign key columns. Select the columns you need, not `SELECT *`.
- Timestamps are UTC in a timezone-aware type. Every table has created/updated timestamps.
- Raw SQL must use parameter binding.
- Query count and index rules: see "Query performance" below (MUST rule 13).

## Migrations

- An applied migration is immutable. Fix forward with a new one.
- A schema change must work with the previously deployed code still running. Use expand/contract: add the new shape, backfill, switch the code, drop the old shape in a later release.
- Backfill large tables in batches, outside the schema migration. Build indexes on large tables without blocking writes.
- Seed/test data never lives in a migration.

## Foreign key actions

Always set `ON DELETE` and `ON UPDATE` deliberately.

| Situation | Use |
|---|---|
| Historical, financial, transactional, audit data | `RESTRICT` / `NO ACTION` |
| Child remains valid, relationship optional | `SET NULL` |
| Truly dependent data (pivot, derived/temporary) | `CASCADE` |

- `CASCADE` is never the default.
- Keep PKs/FKs immutable; don't use `ON UPDATE CASCADE` to support mutable identifiers.
- FK actions must not allow accidental deletion/modification of business-critical history.

## Transactions and locking

- Keep transactions short. Lock only required rows, in a consistent order, with proper indexes, to avoid deadlocks.
- Avoid nested/overlapping transactions and unnecessary queries while holding locks.
- Retry only deadlocks, with bounded attempts/backoff, and only if the operation is idempotent.

## Query performance (MUST rule 13)

**No N+1.** The query count of a request is a constant of the code, not of the data.

- No query inside a loop, in any form: lazy-loaded relation, per-item repository/`get by id`, per-item count, per-row insert/update, per-item call to another service. Load the set once: `WHERE id IN (...)`, a join, an eager load (one extra query per relation level), or a batched/bulk write.
- Never join two or more to-many relations in one query (row explosion). Load each collection with its own `IN` query.
- Existence is `EXISTS`, not `count > 0` and not loading rows. Counts for a list come from `COUNT` in the same query or a grouped query, never one per row.
- Lists fetch `limit + 1` to know whether more exist. A total count runs only when the client needs it, and is cached or bounded on large tables.
- Select only the columns used. Never load large text/JSON/blob columns into a list.
- Heavy aggregation (reports, dashboards, leaderboards) is precomputed (summary table, materialized view, counter column, job), not computed from the base tables on each request.

**Indexes match queries.**

- Every new list/filter/sort/join ships with its index in the same migration. Name the query it serves in the migration or PR.
- Composite order: equality columns first, then the range or sort column. It must match `WHERE` and `ORDER BY` (direction included) so no sort step remains. `tenant_id` leads on tenant-owned tables that are always filtered by tenant. Add a unique tie-breaker (`id`) to every paginated sort.
- An index on `(a, b)` already serves `a`: drop the redundant `(a)`. Do not index low-cardinality columns alone (boolean, status); use a composite or a partial index.
- Partial index for the live subset (`WHERE deleted_at IS NULL`, `WHERE status = 'pending'`). Covering/included columns only for hot read paths.
- Do not defeat an index: no function or cast on the indexed column (`LOWER(email)`, `DATE(created_at)`, implicit type mismatch) unless an expression index exists, no leading-wildcard `LIKE '%x'` (use full-text or trigram search), no `OR` across different columns without an index for each branch.
- Every index costs writes. A write-heavy table gets only the indexes its queries need; review and drop indexes the database reports as never used.

**Prove it.**

- Run `EXPLAIN (ANALYZE, BUFFERS)` (or the engine's equivalent) for every new or changed hot query on data of production-like volume. A sequential scan on a 10-row table proves nothing. Accept: index scan/seek on the expected index, no sort node on paginated lists, estimated rows close to actual. Put the plan in the PR.
- A test asserts the query count for a list endpoint with 1 row and with many rows, and the counts are equal. Lazy loading is disabled (throws) in tests and development.
- Production logs slow queries (threshold set per project) and reports the top queries by total time. Every query has a timeout. Review them on a schedule, and when one is slow, fix the query or index, not the timeout.
