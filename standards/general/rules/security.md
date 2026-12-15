# Security (easy-to-miss items)

Standard web security practice applies (CSRF, parameterized queries, output escaping, authz, validation). Items below are the ones to actively enforce.

## Uploads

- Never trust filename, extension, or client MIME. Validate actual file bytes.
- Images: max **2 MB**, **reject SVG**, validate real image content, server-generated filenames, never derive extension from the original filename.
- Flow: upload -> temporary storage -> backend validation -> form submit -> permanent storage/S3.
- Temporary files are cleaned by a scheduled job (00:00 daily).
- Private files use private storage with authorization or signed URLs.
- High-security cases: decode/re-encode image and validate dimensions.

## Authentication and sessions

- Deny by default: a new route is authenticated and authorized unless explicitly marked public.
- Passwords: the framework's hasher (argon2id or bcrypt). No custom crypto. Random values come from a CSPRNG.
- Reset tokens, OTPs, invites, and API keys: stored hashed, single-use, short expiry, compared in constant time.
- Session cookie: `HttpOnly`, `Secure`, `SameSite=Lax` or stricter. Rotate the session ID on login and privilege change; invalidate sessions on logout and password change.
- No user enumeration: login, register, and password reset give the same response whether or not the account exists.
- CORS: explicit origin allowlist. Never `*` or a reflected origin together with credentials.
- Audit-log sensitive actions (login, permission change, payment, export, deletion): who, what, when, from where. Append-only.

## Tokens (PASETO, not JWT)

Tokens the project issues itself and verifies itself are **PASETO v4**. Do not issue JWT in new code.

- `v4.local` (symmetric, encrypted) when only this service reads the token. `v4.public` (Ed25519) when other services verify with the public key and must not be able to mint tokens. Use v3 only when a compliance requirement forces NIST algorithms. Never v1/v2.
- The version and purpose are fixed by the call, never read from the token. Reject any token whose prefix is not exactly the expected `vN.purpose`. There is no algorithm negotiation and none is allowed.
- Always set and verify `exp`, `iss`, `aud`, `sub`, and a unique `jti`. Access tokens live 15 minutes or less. Use an implicit assertion (for example the tenant or session ID) to bind a token to its context.
- The footer is authenticated but not encrypted. Put only a `kid` there, never secrets or personal data, and parse it only after the token verified (or to pick the key by `kid`).
- Keys come from the secret manager, one key per environment and purpose, never shared between `local` and `public`. Rotate with `kid`, accepting old keys until their tokens expire.
- Stateless tokens cannot be revoked. Logout, password change, and role change invalidate through a server-side check: a session/token-version record or a `jti` deny list that lives until `exp`.
- A bearer token is sent in the `Authorization` header or an `HttpOnly` cookie, never in a URL or `localStorage`.
- JWT is accepted only where an outside standard or provider mandates it (OIDC ID tokens, a provider's signed callbacks). Then: pinned algorithm, verify the signature, `exp`, `iss`, `aud` (and `nonce` for OIDC), and never use it as our own session token.
- An existing project that issues JWT keeps working. Moving it to PASETO is an auth semantic change: it needs approval and a period in which the API accepts both.

## API response headers

Set once, in one central place per service, on **every** API response, including errors (4xx/5xx), `401`/`403`/`429`, and the API docs/spec endpoints.

- `X-Robots-Tag: noindex, nofollow`. This header is what search engines obey. A `robots.txt` `Disallow` does not replace it (a blocked URL is never fetched, so the header is never seen), but may be added on API-only hosts.
- `Cache-Control: no-store` by default. This covers every authenticated, user-specific, tenant-specific, or sensitive response, token and session endpoints, and every response with `Set-Cookie`.
- A route opts out only deliberately, and only when its response is public and identical for all callers (a public catalog, a static config). It then sets its own `Cache-Control: public, max-age=N` (with `ETag`) and sends no `Set-Cookie`. If the response varies, add `Vary` (`Accept-Language`, `Accept-Encoding`, and `Authorization` if it can vary by caller). The central code never overwrites a header a route set on purpose.
- Pages that must be indexable (marketing, public content) are not API responses and are not affected.
- Test the headers: success, validation error, `401`, `404`, and one opted-out public route.

## Other

- SSRF: when fetching user-controlled URLs, validate scheme, destination, private/internal IP ranges, and redirects.
- Redirect targets from input (`next`, `return_url`) must be a same-origin relative path or on an allowlist.
- Prevent path traversal and command injection (never pass untrusted input to a shell/process).
- Collect the minimum personal data; mask it in logs, exports, and error reports.
- CI runs the ecosystem's dependency audit tool.
- Rate-limit auth, OTP, password reset, public APIs, uploads, search.
- Webhooks: validate signature and payload, handle duplicates, avoid long synchronous work.
- Security headers via one central place: CSP (no blanket `unsafe-eval`/`unsafe-inline`), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `frame-ancestors`/`X-Frame-Options`, and HSTS only when HTTPS is fully enforced. They must not break trusted integrations.
- Shared caches must never leak tenant/user/permission-specific data; cache keys include tenant, user, resource, locale, permissions as relevant.
