# Realtime: SSE by default, WebSocket only for two-way (principles)

## Choosing the transport

- **Server -> client only: use SSE.** Notifications, progress of imports/exports, order/payment status, live dashboards, AI token streaming. The client sends data (if any) through normal HTTP requests.
- **WebSocket only when the client must send frequent, low-latency messages over the same connection:** chat, typing indicators, presence, collaborative editing, multiplayer. Use the project's existing WebSocket stack; don't add another.
- Don't use WebSocket just because it is "realtime". Don't use polling when SSE fits.
- If unsure, ask: "Does the client need to push messages on this same channel?" No -> SSE.

## SSE requirements

- Response headers: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no` (disable proxy buffering). Flush after each event.
- Use event `id` and support `Last-Event-ID` so clients resume after reconnect without losing or duplicating events.
- Send a periodic heartbeat comment (e.g. every 15-30s) to keep proxies from closing idle connections.
- Bound connection lifetime (e.g. close after N minutes and let `EventSource` reconnect) and bound connections per user.
- **Authenticate and authorize server-side at connect time**, per resource and tenant. `EventSource` cannot set custom headers: use the session cookie, or a short-lived signed one-time token. Never put long-lived tokens in the URL (they leak into logs).
- Tenant isolation: stream only that tenant's/user's events; derive tenant/user from the authenticated context, never from query params.
- Fan out via a pub/sub source (e.g. Redis) or queued events. Never poll the DB in a tight loop per connection.
- **Release session lock and DB connections before streaming.** Never hold a transaction, row lock, or session lock while a stream is open.
- Event payloads are JSON with a stable `type`/error `code`; never include secrets or data the user isn't authorized to see.
- Each open SSE connection occupies a worker/thread for its lifetime on blocking runtimes. Cap concurrent streams and keep long streams from starving normal requests. Clean up on client disconnect so loops, handles, and subscriptions are released.

## WebSocket requirements (when justified)

- Private/presence channels authorized server-side; channel names are tenant-scoped.
- Client-to-server messages are untrusted: validate, authorize, and rate-limit them like any HTTP input.
- Don't broadcast sensitive data on public channels. Broadcast IDs/minimal payloads and let the client fetch details through authorized endpoints when appropriate.

## Frontend

- Close `EventSource`/socket and remove listeners on component unmount; avoid duplicate connections per page.
- Handle `error`/reconnect states with visible feedback (no silent failure), following the async-feedback rules in `frontend.md`.
- Treat received events as untrusted data: render with escaping, not as raw HTML.

## Tests (write first)

- SSE endpoint: correct headers, event format (`id`, `event`, `data`), unauthorized/cross-tenant access rejected, `Last-Event-ID` resume, heartbeat, connection ends at the lifetime limit.
- WebSocket channels: authorization (guest, wrong tenant, owner), payload shape, client message validation.
