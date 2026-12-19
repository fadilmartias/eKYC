---
paths:
  - "**/*.{tsx,jsx,vue,svelte,astro,html,css,scss}"
  - "**/views/**"
  - "**/templates/**"
---

# Frontend rules (principles)

## UX

- Accessibility applies to every screen, including admin: labelled inputs, full keyboard operation, visible focus, focus trapped in and restored after modals, AA contrast, never color alone to convey state.
- Forms keep the user's input on error and use the right `type`, `inputmode`, and `autocomplete`.
- Every required input shows a red asterisk (`*`) after its label. The asterisk is `aria-hidden`; the input itself carries `required` (or `aria-required="true"`). Show a short "* wajib diisi" note once per form. Optional inputs get no marker.
- Every link has a `title` (a short, meaningful description of the destination, localized). `title` is extra: an icon-only link still needs an accessible name (`aria-label` or visible text). Images need `alt`, not `title`.
- Every list has an empty state. Filter, sort, and page live in the URL so the view survives reload and sharing.
- Debounce search-as-you-type and cancel or ignore stale responses, so an old request never overwrites a newer one.
- Format dates, numbers, and currency with the locale API, never by hand.
- Never keep session tokens in `localStorage`/`sessionStorage`.
- Mobile-first, responsive across all supported breakpoints.
- No native `alert()`/`confirm()`. Use a modal confirmation for important/destructive actions and a toast for lightweight feedback.
- Every async action shows loading, success, and failure. Block duplicate submission while pending.
- Destructive actions require confirmation and, where possible, offer Undo.
- Map backend validation errors to the correct form fields. Use `error.details` (field -> messages). Branch on `error.type`, not message text.
- Every error the user sees follows MUST rule 14: plain language, what happened and what to do. Render a translated text chosen by `error.type`; render backend `message` only when it is already friendly. Never render a field path, code, exception text, or raw API string. Unknown error: generic friendly text with a retry action. Network error and timeout get their own friendly texts.
- Use existing design tokens/theme utilities instead of arbitrary values.
- Optimistic UI only for fast, reversible, low-risk actions (likes, toggles, follows), always with rollback. Never use it to bypass backend validation/authorization.

## Loading states

- Skeleton for persistent content (cards, tables, lists, dashboards); spinner for small localized actions; progress bar for uploads/imports/exports; top loading bar for page navigation.
- Preserve layout dimensions (no CLS). Use `aria-busy` / `aria-live`.
- Never leave an indefinite loading state: always resolve to success, error, empty, or retry.

## Images and performance (protect LCP, CLS, INP)

- Above-the-fold hero/LCP image: `fetchpriority="high"` (only that one). Other images: `loading="lazy"`.
- Reserve space with explicit dimensions or aspect ratio.
- Every image has a fallback/error state that cannot loop infinitely.
- Use `srcset`/`sizes` and WebP/AVIF where appropriate; don't ship oversized images.
- Don't block initial render with unnecessary JS, requests, or third-party scripts.

## Animation

- Prefer CSS; animate `transform` and `opacity`, not layout properties (`width`, `height`, `top`, `margin`, `padding`).
- Respect `prefers-reduced-motion: reduce`.
- Keep interaction animations short; never delay content or block interaction; no layout shift.
- No animation library for things CSS can do. Avoid infinite loops and heavy effects (large blur, backdrop-filter, big shadows).
- JS animations must be cancellable and clean up timers, listeners, observers, and animation frames.
- Accordions: CSS Grid `grid-template-rows: 0fr` -> `1fr` with `overflow: hidden`. Don't animate `height: auto` or measure height in JS.

## SEO and accessibility (public/indexable pages only; not admin/authenticated pages)

- Title, meta description, canonical, Open Graph, `hreflang` (multilingual uses `/{lang}`), and JSON-LD that reflects real page content.
- Server-render important SEO content; don't hide it behind interaction or delayed client loading.
- Semantic HTML (`header`, `nav`, `main`, `section`, `article`, `footer`) and a logical heading hierarchy.
- Meaningful images have descriptive `alt`; decorative images use `alt=""`.
- Review new public pages for SEO, accessibility, responsiveness, and Core Web Vitals before completion.
