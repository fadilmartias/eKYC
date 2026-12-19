# API responses and errors (principles)

## Response envelope

All API responses go through one shared response helper. Never hand-build response shapes in handlers.

Success (single or list):

```json
{
  "data": {},
  "message": "optional",
  "meta": { "requestId": "req_{uuidv7}", "timestamp": "2026-11-17T04:30:00Z" }
}
```

Success, cursor pagination (`data` is the list):

```json
{
  "data": [{ "id": "prod_95", "name": "Kemeja Flanel" }],
  "meta": {
    "requestId": "req_{uuidv7}",
    "timestamp": "2026-11-17T04:30:00Z",
    "limit": 2,
    "nextCursor": "prod_96",
    "hasMore": true
  }
}
```

Success, offset pagination:

```json
{
  "data": [{ "id": "1", "name": "Kemeja Flanel" }],
  "meta": {
    "requestId": "req_{uuidv7}",
    "timestamp": "2026-11-17T04:30:00Z",
    "page": 1,
    "limit": 10,
    "totalData": 150,
    "totalPage": 15
  }
}
```

Error:

```json
{
  "error": {
    "code": 422001,
    "type": "VALIDATION_ERROR",
    "message": "Beberapa input tidak valid.",
    "details": {
      "email": ["Format email tidak valid."],
      "password": ["Password minimal harus 8 karakter."]
    },
    "docUrl": "https://doc.com"
  },
  "meta": { "requestId": "req_{uuidv7}", "timestamp": "2026-11-17T04:25:00Z" }
}
```

- **JSON key casing:** every API request and response key is `camelCase` (`requestId`, `nextCursor`, `hasMore`, `totalData`, `totalPage`, `docUrl`). New project: `camelCase` always. Existing project whose API mostly uses `snake_case`: keep `snake_case` and stay consistent, never mix both in one API. Prefer `camelCase` whenever the project is free to choose. Only keys follow this rule; error `type` values stay `UPPER_SNAKE_CASE`.
- Every response, success or error, MUST carry `meta.requestId` (`req_` + UUIDv7) and `meta.timestamp` (ISO 8601 UTC). The same request ID appears in the logs.
- Pagination info lives in `meta`, never beside `data`. Use cursor pagination for growing lists, offset only when the client needs page numbers or totals.
- `message` is optional on success. `error.message` is REQUIRED (localized, safe to show).
- `error.message` and every `error.details` message are written for a layperson (MUST rule 14): say what happened and what the user can do. Name a field by its label (`Nomor telepon peserta ke-2`), never by its path (`items.0.attendees.1.phone`). No codes, jargon, or exception text. A frontend that finds an unfriendly message maps it by `error.type` and asks the backend to fix it.
- `error.type` is the stable `UPPER_SNAKE_CASE` identifier (`ORDER_NOT_FOUND`). `error.code` is the stable numeric code: the HTTP status followed by a 3-digit sequence (`422001`).
- `error.details` is optional: field name -> list of messages for validation errors, or extra structured context for other errors.
- `error.docUrl` only when documentation for that error exists. Omit the field otherwise, never send an empty or placeholder URL.
- Shape returned data with explicit resources/DTOs, never raw persistence models.
- The response helper is used only at the HTTP boundary, never inside service/domain code.
- Frontend logic depends on `error.type` (or `error.code`), never on translated `message`.
- Keep validation errors (422) and business-state errors (409 etc.) distinguishable.
- Status matches the outcome: `400` malformed, `401` unauthenticated, `403` forbidden, `404` not found (also for another tenant's resource, so existence is not revealed), `409` state conflict, `422` validation, `429` rate limited.
- `429` MUST send `Cache-Control: no-store`, and `Retry-After` whenever the wait time is known.
- JSON values: timestamps ISO 8601 UTC, money as a decimal string plus currency, IDs as strings.
- List endpoints are always paginated with a server-enforced maximum page size. Filter and sort fields are allowlisted.
- Contract changes are additive. Removing or renaming a field, error type/code, or status is a breaking change (needs approval, ships as a new version).
- Retryable non-idempotent requests (create order, pay) accept an idempotency key and return the original result on replay.
- **No valid session:** respond `401` with `error.type: "USER_NOT_LOGGED_IN"` whenever a protected endpoint is called without a valid session (missing, expired, or revoked). Clients treat only this type as "log the user out". Other 401s (`INVALID_CREDENTIALS`, ...) use their own types and do not end the session. A logged-in user without permission gets `403`, never this code.

## Errors

- Expected business failures are typed domain errors with stable `UPPER_SNAKE_CASE` types (`ORDER_NOT_FOUND`, `ORDER_ALREADY_PAID`, `INSUFFICIENT_BALANCE`, `PAYMENT_TIMEOUT`, ...).
- Domain errors never return HTTP/JSON/redirect responses and never assume a transport. Mapping to a response happens only in one central place, based on execution context (API, web, CLI, queue).
- The central mapper assigns each error: HTTP status, error type and numeric code, localized message, and log level.
- Wrap infrastructure/provider errors into application errors at the boundary, **preserving the original as the cause**.
- Never swallow errors: either produce the response or propagate.
- Expected business failures are not logged as system errors. Unexpected errors are logged with context (request ID, user ID, tenant ID, resource ID, provider, code) and return a safe message.
- Never expose stack traces, SQL, paths, provider internals, or credentials to clients.
- Don't use errors for normal control flow.
