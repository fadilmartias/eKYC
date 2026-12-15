# Rich text / stored HTML (any editor)

**Project decision: rich text is stored as sanitized HTML, not editor JSON.** Do not switch to JSON (or add a parallel JSON column) without approval. The editor is irrelevant to security: treat its output as untrusted user input. Dangerous markup is stripped **on write**, on the server.

- Sanitize on input, server-side, in one central place. Never scatter `strip_tags`/regex calls across handlers. Never sanitize in the frontend only; editor config is UX, not security, and can be bypassed by sending requests directly.
- Use a real allowlist-based sanitizer library. Never hand-roll regex, and never use a blacklist like "remove `<script>`".
- The allowlist permits what the editor legitimately produces (keep it in sync with the editor's enabled features; review it if the editor changes): headings, paragraphs, lists, bold/italic/underline, links, tables, blockquote, code, images, safe inline alignment/color styles. It removes everything else, specifically:
  - `<script>`, `<iframe>`, `<object>`, `<embed>`, `<form>`, `<meta>`, `<link>`, `<base>`, `<style>`, and `<svg>`/`<math>`
  - Event-handler attributes (`onerror`, `onclick`, `onload`, ...)
  - `javascript:`, `data:` (except validated images if needed), and `vbscript:` URLs in `href`/`src`
  - CSS that can execute or exfiltrate (`expression()`, `url()` in style, `position: fixed` overlays)
- Links: allow only `http`, `https`, `mailto`, `tel`. Add `rel="noopener noreferrer"` to external links.
- Images inside rich text follow the Uploads rules in `security.md`.
- Rendering unescaped HTML is allowed **only** for fields sanitized at write by the central sanitizer. Any other user-controlled value is escaped. Flag every new unescaped render in review.
- Rows saved before the sanitizer existed, or imported/seeded/written by raw queries, may be unsanitized. Route all writes (including imports and admin tools) through the same sanitizer, and run a one-time cleanup for legacy data.
- Keep an automated test with a corpus of XSS payloads (`<img src=x onerror=...>`, `<a href="javascript:...">`, `<svg onload=...>`, nested/malformed tags) asserting they are neutralized while normal formatting survives.
- Defense in depth: CSP without `unsafe-inline`/`unsafe-eval` so a sanitizer miss is not automatically exploitable. If the allowlist is tightened later, re-sanitize stored content.
