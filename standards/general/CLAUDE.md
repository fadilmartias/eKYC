# General Engineering Standards

Framework-agnostic. A stack file (`standards/<stack>/CLAUDE.md`) adds the idiomatic form of these rules. In an existing project, its working architecture and conventions win: never refactor just to match this file.

## Agent behavior

1. Read before writing: the code you change, its consumers (grep before touching shared code), and the surrounding conventions. Match them.
2. Make the smallest correct change. No unrelated refactors, speculative features or options, new abstractions, or compatibility shims nobody asked for.
3. Verify, don't guess. Check an API, flag, or config key against the installed version (lockfile, installed source, docs) before using it. Never invent one.
4. Fix the root cause. Never get green by suppressing: no ignored lint/type errors, catch-all handlers, silent fallbacks or defaults, or weakened tests.
5. Leave no debris: debug output, commented-out code, unused code, stray files. Comments explain why, never what you changed.
6. Never hand-edit generated files, lockfiles, or vendored code; regenerate them with the tool. Never read, print, or commit `.env` values.
7. **Work test-first (TDD)**, see the workflow below.
8. ASK for explicit approval before any of these:
   - Destructive or irreversible migrations or commands (drop, truncate, reset, wipe, bulk delete, force-push)
   - Breaking API/route/queue/event contract changes
   - Auth, permission, or DB semantic changes
   - Adding a dependency
   - Committing or pushing, unless the task asked for it. Never bypass hooks.
9. If the same fix fails twice, stop and report what you tried and what you observed. Don't loop.
10. Done = new tests pass, the full suite, formatter, linter, and type check are green, `progress-tracker.md` is updated, AND (when the project has a What's New page, item 12) every user-visible change has its entry. Report the commands you ran and their result; say plainly what you did not run or verify.
11. **At the start of every session, load the `antislop` skill** (core filter), before any other work. Then load the derived skill that matches the task, only when the task touches it:
    - `antislop-code`: writing, editing, or reviewing code comments
    - `antislop-ui`: building or editing any interface (color, layout, components, motion, page performance)
    - `antislop-layoutmobile`: layouts that reflow from phone to desktop (grids, overflow, tap targets)
    - `antislop-human`: accessibility (contrast, keyboard, focus, states, affordances)
    - `antislop-copywriting`: prose, headlines, CTAs, UI text, docs
12. **What's New page (end-user products).** At project start, or when adopting these standards in a project without one, ASK once whether to build it. Recommend yes when the target users are end users; recommend no for API-only services, libraries, and internal tools. Record the answer in `progress-tracker.md` "Current Plan" and do not ask again. If yes, follow `rules/changelog.md`: each user-visible change adds its translated entry in the same change.

## Development workflow (TDD, mandatory)

For every new feature, behavior change, and bug fix. Not for docs, formatting, config-only changes, or pure renames: run the existing suite instead.

1. **Spec first.** Restate the desired behavior and contract (request/response schema, error codes, DB state, jobs/events). If ambiguous, ask ONE clarifying question or list your assumptions before writing anything.
2. **Red.** Write the test(s) that encode that contract. Run them and confirm they fail on the assertion (missing behavior), not on a typo, missing symbol, or setup error: add just enough scaffolding first. Show the failing output.
3. **Green.** Write the minimal code to pass. Nothing beyond what the tests require.
4. **Refactor.** Clean up with tests green.
5. Repeat in small cycles, one behavior per cycle. Run only the relevant tests during a cycle, the full suite before declaring done.

Hard rules:
- Never write implementation before its failing test exists.
- Never edit, weaken, skip, or delete a test to make it pass. If a test looks wrong, stop and ask.
- Bug fix: first write a test that reproduces the bug.
- Existing code without tests: add a characterization test of current behavior before changing it.

## Progress tracking (mandatory)

`progress-tracker.md` (project root; the entry format is inside the file) holds the Plan, Todo, In Progress, and Done lists. Keep it current as you work, not at the end.

- **Session start:** read it first. Resume In Progress items before starting anything new.
- **Plan made:** write it under "Current Plan" (goal, scope, decisions, out of scope) and split it into **Todo** tasks BEFORE writing any test or code.
- **Task started:** move it to **In Progress** and keep `phase` current (RED -> GREEN -> REFACTOR; `BLOCKED` with a note when waiting on a decision).
- **Task finished** (its tests pass, full suite green): move it to **Done** with date, 1-2 line summary, test names, and key files.
- **Work discovered mid-task:** add it to Todo. Never widen scope silently.
- **Before stopping:** the tracker reflects the real state.
- Never rewrite other tasks' history or reuse IDs. No secrets. When Done exceeds ~30 entries, move the oldest to `docs/progress-archive.md`.

## Non-negotiable rules (MUST)

1. **Tenant isolation and ownership are enforced server-side.** Never trust client-provided user ID, tenant ID, price, discount, role, status, payment amount, or provider. Authorize each requested resource explicitly (prevents IDOR).
2. **Money uses exact decimals or a Money abstraction.** Never binary floats.
3. **Atomic multi-step operations use DB transactions.** Balance, stock, quota, voucher, and payment operations must be race-safe (row locks, atomic updates, unique constraints, or optimistic locking).
4. **No slow external/network calls inside a DB transaction.**
5. **Webhooks and critical provider operations are idempotent** (idempotency key / external ID + unique constraint). Verify webhook authenticity.
6. **Transport handlers are thin.** Business logic lives in a service/use-case layer or background jobs, not in HTTP handlers.
7. **Mass assignment is allowlisted.** Never bind request input straight onto persisted models.
8. **Never hardcode or log secrets** (keys, tokens, passwords, OTPs, cookies, payment credentials).
9. **Long-lived processes are safe:** no request-specific state in globals, statics, or shared singletons.
10. **All user-facing text is translatable.** Validation messages are localized.
11. **Docker-ready.** Every project builds and runs from a Dockerfile plus a compose file for local dev. See `rules/docker.md`.
12. **Strict types, no silent coercion.** Use the strictest type-checking mode the language offers, enabled in every file or in the compiler/linter config. At the boundary, validate the type of each field (a numeric string is not a number), reject fields the schema does not list, and never coerce implicitly. Compare with strict equality only. No `any`/untyped escape hatches. Coerce only on purpose, at one named boundary (form-encoded and query-string input is always text).
13. **Constant query count, index-backed queries.** The number of queries an endpoint or use case runs never depends on how many rows it returns: no query in a loop (lazy relation access, per-item repository call, per-item API call). Every filter, join, and sort on a growing table has a matching index, proved with `EXPLAIN` at realistic data volume. A test fails when the query count grows with the data. Details: `rules/database.md`, "Query performance".
14. **Never show a technical error to the end user.** Every error message the user sees is plain, human-friendly language: it says what happened and what the user can do next. Never show a field name or path (`items.0.attendees.1.phone`), an error code (`VALIDATION_ERROR`), jargon ("duplicate value", "payload"), an exception message, or raw text from an API/backend. A backend message that is not yet friendly is translated on the client before display (by `error.type`, with a generic friendly fallback), and the backend owner is asked to fix it at the source. Details: `rules/api-errors.md`.

## Conventions (SHOULD)

- Model finite states/types as enums; explicit input and output types; no ambiguous boolean params (use an options object).
- Validate at the boundary with a schema/validator; return explicit response shapes, never raw persistence models.
- Enforce limits server-side: page size, request body, upload size, string length.
- Never unbounded list queries on growing tables; paginate or batch. Prefer cursor pagination for logs, orders, transactions, messages.
- Heavy work goes to queues (import/export, PDF, image, AI, scraping, notifications, webhook processing). Jobs define timeout, retries, backoff, and failure handling, are safe to run twice, and take IDs, not large objects.
- Every external HTTP call has a timeout; retry only transient failures with bounded backoff.
- Multi-provider integrations use an interface + factory/resolver.
- Realtime: **SSE for one-way server -> client; WebSocket only when two-way is truly needed.** Details in `rules/realtime.md`.
- Config: environment is read in one typed config module, validated at startup (fail fast). Nothing else reads env.
- Time: store and transmit UTC (ISO 8601); convert to the user's timezone only at display. Time-dependent logic takes an injectable clock.
- Logs are structured and carry a request/correlation ID that is passed on to jobs and outbound calls. No secrets or personal data in logs.
- Don't abstract just because two things look similar. Duplication beats a bad abstraction.
- Production: debug off, error-level logging, daily rotating logs with finite retention.

## Domain rules

`rules/`: `database.md`, `api-errors.md`, `security.md`, `rich-text.md`, `testing.md`, `frontend.md`, `realtime.md`, `docker.md`, `changelog.md`. Stack folders hold the idiomatic implementation of each.
