# Testing rules (TDD, principles)

Tests are written BEFORE the code and define the contract. They are the spec.

## A test must encode the desired schema

Assert the contract, not just "it returns 200":

- **API response shape** for the success and error envelopes, including `meta.requestId`/`meta.timestamp`, pagination `meta`, and `429` headers (`Cache-Control: no-store`, `Retry-After`).
- **Stable error `type`/`code`** and HTTP status for each failure (never assert on translated message text).
- **DB state:** rows created/removed, counts, and DB-level rules (unique violation, FK restrict blocks parent deletion, set-null/cascade behave as designed, not-null).
- **Side effects:** jobs enqueued, events emitted, notifications sent, with correct payload and queue.
- **Authorization:** each protected endpoint tested as guest, wrong-tenant user, wrong-role user, and owner.

## Shape of a test

- Name tests by behavior: `rejects_payment_when_order_already_paid`, not `test_pay_1`.
- One behavior per test. Arrange / Act / Assert. Prefer several small tests over one large one.
- Build data with factories/builders, stating only the fields the test is about.
- Cover boundary values: empty, zero, negative, maximum, duplicate, unicode.

## What to fake and not fake

- Use the real database. Don't mock your own persistence layer or services.
- Fake only external boundaries: HTTP providers (with timeout and failure variants), queue, events, mail, notifications, storage.
- Deterministic: frozen clock, seeded randomness, no sleeps (wait on a condition).
- Tests must not depend on order, real network, or leftover data.

## Required coverage by area

Critical logic (auth, authorization, orders, payments, webhooks, balance, stock, voucher, upload, providers) always needs tests for:

- Happy path
- Unauthorized / forbidden / cross-tenant access
- Validation failure (422) and not found (404)
- Duplicate request and duplicate webhook (idempotency)
- Provider timeout / failure / invalid response
- Insufficient balance / stock; already-processed state
- Race conditions where relevant (e.g. concurrent balance or voucher use)
- List and detail endpoints: the query count is equal for 1 row and for many rows (MUST rule 13); lazy loading throws in tests
- Rich text: XSS payload corpus is neutralized while normal formatting survives
- Uploads: SVG rejected, spoofed extension/MIME rejected, oversize rejected

## Never

- Never assert on implementation details (private members, call order) when behavior can be asserted.
- Never hit real external services or use production credentials in tests.
