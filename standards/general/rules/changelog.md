---
paths:
  - "**/*changelog*"
  - "**/*whats-new*"
  - "**/*release-notes*"
---

# What's New / changelog (principles)

A page inside the product that tells end users what changed, in their language. It is not a developer changelog (commit log, `CHANGELOG.md`).

## Whether to build it

- Ask the user once, at project start or when adopting these standards (see `CLAUDE.md`, Agent behavior). Recommend **yes** when the target users are end users (customers, members, staff using the UI). Recommend **no** for API-only services, libraries, and internal tools.
- Record the answer in `progress-tracker.md`, "Current Plan". Never ask again.

## One source of truth

- One data file holds every entry. The newest entry is the first one, and its `version` is the only place the app version is defined. The version shown in the UI (footer or "About", linking to the page) and the release tag are read from it or checked against it in CI. Never hardcode the version anywhere else.
- Order: newest first, strictly descending.

## Entry shape

```json
{
  "version": "0.14.2",
  "releasedAt": "2026-12-18",
  "summary": "changelog.0_14_2.summary",
  "new": [],
  "improved": ["changelog.0_14_2.improved.1"],
  "fixed": [],
  "changed": [],
  "removed": [],
  "security": []
}
```

- `version`: `MAJOR.MINOR.PATCH`. New capability, or a changed or removed workflow: raise MINOR. Improvement or fix: raise PATCH. MAJOR only when the owner decides (relaunch, rebrand): ask.
- `releasedAt`: ISO 8601 date. Display it with the locale date API.
- `summary`: one sentence, the headline of the release.
- Categories, shown with a translated label, in this order: `new`, `improved`, `fixed`, `changed`, `removed`, `security`. Omit an empty category.
- Every value of `summary` and of each list item is a translation key (MUST rule 10), never literal text. Every supported locale has every key. Version, date, and category names are data, not text.

## Writing an entry

- Write for the user: what they can now do, or what is different for them. One sentence per item, outcome first ("Pesanan bisa disaring berdasarkan jenis tiket"), no more than about 20 words.
- Follow MUST rule 14 for tone: no code names, field names, ticket IDs, commit hashes, or jargon.
- `changed` and `removed` items say what the user does instead.
- `security`: say that protection improved, never how the hole worked.
- Write only what was actually shipped. Skip refactors, tests, docs, dependency bumps, and anything the user cannot notice.
- A release that is not deployed yet takes new items in its existing top entry. After deploy, the next change opens a new entry with a bumped version.

## Not forgetting

- Done (`CLAUDE.md` rule 10 of Agent behavior) includes the entry for every user-visible change, written in the same change, in every supported locale.
- One check in the test suite fails when: an entry has an invalid `version` or date, order is not descending, an entry has no `summary` or no category, a category is empty, a key is missing in any locale, or the UI version differs from the top entry.
