---
paths:
  - "tests/**"
  - "**/test_*.py"
  - "**/conftest.py"
---

# FastAPI testing (overlay on general/rules/testing.md)

- `pytest` with async tests (`pytest-asyncio` in auto mode, or `anyio`). Configure it once in `pyproject.toml`; do not decorate every test.
- HTTP tests use `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")` against `create_app(test_settings)`. `TestClient` is acceptable only in a plain-sync test. Run the lifespan in the fixture (`asgi-lifespan`'s `LifespanManager`) so startup wiring is exercised.
- Fake external boundaries with `app.dependency_overrides[port_dependency] = ...`. Clear overrides in fixture teardown. Do not patch internals with `mock.patch` when an override fits.
- Route-level tests assert, per endpoint:
  - the route table (method + path) against `openapi/*.json`,
  - auth wiring: guest gets 401 with `error.type: "USER_NOT_LOGGED_IN"`, wrong tenant gets 403/404, wrong role gets 403,
  - the response envelope: status, `error.type` and numeric `error.code` (never the message text), `meta.requestId` (`req_` + UUIDv7) and `meta.timestamp` on every response including `401`, `413`, `429`, and `500`,
  - strictness: a numeric string for an `int`, `1` for a `bool`, and an unknown field are each rejected with 422,
  - the 422 shape for a bad body, a wrong type, and an unknown field (`extra="forbid"`),
  - headers: `X-Robots-Tag: noindex, nofollow` and `Cache-Control: no-store` on a success, a 422, a 401, and a 404, and the explicit `Cache-Control` on each `public_cache` route,
  - tokens: wrong version/purpose prefix, expired, wrong `aud`/`iss`, tampered, and revoked `jti` are all rejected.
- `application` tests use hand-written in-memory fakes of ports, no HTTP and no DB. Do not mock your own use cases.
- Repository/integration tests use a real Postgres from compose and are marked `@pytest.mark.integration`; the default run may deselect them locally but CI runs them. Details in `database.md`.
- Task handlers: call the function directly with plain arguments; assert that running it twice is safe and that the enqueue happens after commit.
- Inject the clock (a `Clock` port or `time-machine`/`freezegun`). No `asyncio.sleep` for synchronization: await the event or condition.
- Factories (`polyfactory` or plain builder functions) state only the fields the test is about. Fixtures are function-scoped unless the resource is expensive and read-only.
- Assert Pydantic output through the HTTP response, not by calling `model_dump()` on your own schema.
- Never `pytest.skip`/`xfail` to get green. Never `-p no:warnings`: fix deprecation warnings (`filterwarnings = ["error"]` in config for new projects).
- Gate: `ruff check`, `ruff format --check`, `mypy`, `lint-imports`, `pytest --cov` (coverage is a signal, not a target), `pip-audit`.
