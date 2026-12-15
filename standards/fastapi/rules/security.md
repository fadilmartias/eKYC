---
paths:
  - "app/delivery/**"
  - "app/infrastructure/**"
  - "app/main.py"
  - "pyproject.toml"
---

# FastAPI security (overlay on general/rules/security.md)

Standard practice applies (authz, validation, parameterized queries). Items below are what a FastAPI agent gets wrong without being told.

## Authentication

- `OAuth2PasswordBearer` / `HTTPBearer` only extract the token (and feed the OpenAPI docs). They verify nothing. Verification lives in `get_current_principal`.
- Self-issued tokens are **PASETO v4** (`general/rules/security.md`, "Tokens"). Library: `pyseto` (supports `v4.local` and `v4.public`); check its maintenance and the installed version's API before use, and get approval to add it (general rule 8).
- Wrap it in one `TokenService` port in `application` with `issue(principal)` and `verify(token)`. `verify` builds the key with the fixed version and purpose, passes the expected `iss`/`aud` and implicit assertion, rejects other prefixes, checks `exp` and the `jti` deny list, and raises a domain error of type `USER_NOT_LOGGED_IN` (missing, expired, or revoked) or `INVALID_TOKEN`. Handlers never touch the library.
- JWT appears only to verify an external provider's token (OIDC). Use PyJWT with `algorithms=[...]`, `audience`, `issuer`, and `options={"require": [...]}`. Never `python-jose` (unmaintained), never in our own login flow.
- Passwords: **`pwdlib[argon2]`**. Do not use `passlib` in new code (legacy hashes only, rehash on login). Never `hashlib` for passwords.
- Compare secrets, tokens, and signatures with `secrets.compare_digest`, never `==`. Random values come from `secrets`, never `random`.
- Login, register, and reset run the hash even when the account does not exist (no timing or response enumeration).
- Refresh tokens are stored hashed, rotated on use, and revocable. Access tokens are short-lived.
- Cookie sessions: `response.set_cookie(httponly=True, secure=True, samesite="lax")`. If auth rides on cookies, state-changing routes need CSRF protection; bearer-header APIs do not.
- Authorization is a dependency or a use-case check, never a `if user.role == ...` scattered in handlers. Test that every non-public route rejects a guest (see `testing.md`).

## Input and output

- `extra="forbid"` on request models. Bound every string (`max_length`), collection (`max_length`), and number (`ge`/`le`). Request models inherit the strict `RequestModel` base (MUST rule 12 in `CLAUDE.md`), so silent coercion of IDs, money, and flags is off.
- **Body size limit.** Starlette and uvicorn have no default cap. Enforce it at the proxy and in a pure ASGI middleware that counts bytes while streaming (reject with `413`), never by trusting `Content-Length` alone. Uploads stream to temp storage, not into memory; `UploadFile` only after the limit applies.
- The response type is always an explicit `response_model`/return annotation, so fields not in the schema (password hash, internal flags) cannot leak. Never `response_model=None` on a route that returns a model.
- Parse JSON only through Pydantic. Never `eval`, `pickle`, `marshal`, or `yaml.load` (use `yaml.safe_load`) on external data. Taskiq (or Celery) serializer is JSON; never enable `pickle`.
- Never `subprocess` with `shell=True` or an interpolated command string. Pass an argument list.
- Files: resolve user-supplied paths with `Path.resolve()` and assert they stay under the base directory before `FileResponse`/`open`. Do not mount `StaticFiles` on a directory that holds uploads or secrets.
- Webhooks: read the raw body (`await request.body()`), verify the HMAC with `compare_digest` and a timestamp tolerance, then parse. Dedupe by external ID; enqueue, do not process inline.
- SSRF: outbound fetches of user-supplied URLs go through one helper that resolves DNS, rejects private/loopback/link-local/metadata addresses, pins the resolved IP, and disables or re-validates redirects.

## HTTP surface

- `FastAPI(debug=False, docs_url=None, redoc_url=None, openapi_url=None)` in production (set from settings, not by editing code). `fastapi dev` never runs in production images.
- `CORSMiddleware` with an explicit `allow_origins` list from settings. Never `["*"]` with `allow_credentials=True`; restrict `allow_methods` and `allow_headers`.
- `TrustedHostMiddleware` with the real hostnames. Behind a proxy, `--proxy-headers` with `--forwarded-allow-ips` set to the proxy's address only, never `*` on an exposed port, or `X-Forwarded-For` can be spoofed (and rate limits and audit logs with it).
- Security headers come from one pure ASGI middleware (list in the general rule). Add HSTS only when HTTPS is fully enforced.
- **Robots and cache headers** (`general/rules/security.md`, "API response headers"): the same middleware wraps `send` and on `http.response.start` sets `X-Robots-Tag: noindex, nofollow` (always, replacing any value) and `Cache-Control: no-store` only if the route set no `Cache-Control`. It is the outermost middleware so error responses, `401`/`429`, `/docs`, and `/openapi.json` get them too.
- A public, cacheable route opts out explicitly with a dependency such as `Depends(public_cache(max_age=300))` that sets `Cache-Control: public, max-age=300` and an `ETag`. It never reads the principal and sets no cookie.
- **Rate limiting** (auth, OTP, reset, public API, uploads, search): `slowapi` or an equivalent, with a **Redis backend** so limits hold across replicas. Key by principal when authenticated, else by the trusted client IP. Return `429` in the standard envelope with `Cache-Control: no-store` (required) and `Retry-After` when the wait is known.
- Error responses and the 500 handler return safe messages only. `RequestValidationError` bodies must not echo secrets: strip `input` for password/token fields before responding or logging.

## Secrets and config

- Settings use `SecretStr`; never log or `repr` them. Secrets come from the environment or a secret manager, not from the image, `compose.yaml`, or git.
- Log redaction: a structlog/logging processor removes `authorization`, `cookie`, `password`, `token`, `otp`, and `secret` keys. Never log request bodies by default.
- No `assert` for security checks (stripped under `-O`). Raise the proper error.

## Supply chain

- `uv.lock` is committed and installs use `--frozen`. CI runs `pip-audit` and `ruff check` with the `S` (bandit) rules enabled. Adding a dependency needs approval (general rule 8); prefer maintained packages with recent releases.
- Scan the built image in CI (for example `trivy image`) and rebuild on base-image security updates.
- The container runs as non-root with a read-only root filesystem where the app allows it (`read_only: true`, writable `tmpfs` for `/tmp`), and drops capabilities (`cap_drop: [ALL]`).
