# Data Model: Content Protection

## Release record (one object per subscriber)

| Field | Type | Notes |
| --- | --- | --- |
| object name | string | HMAC-SHA256 of `release-scid:<Stripe customer id>` with the deployment's signing key, base64url |
| `v` | int | Format, 1. Any other value is unreadable, and unreadable means no text (FR-017) |
| `month` | string | `YYYY-MM` (UTC) of `month_blocks` |
| `month_blocks` | int | New blocks released this month |
| `files` | object | Drive file id → bitmap of blocks received (bit n is characters 100n to 100n+99), zlib then base64 |

Never in it: document text, patterns, file names, the Stripe id, an email, an address, a time of day.

The object's Cloud Storage generation is its version: a write names the generation it read, and fails if another write came first. `startup-check` is an empty record written at each start.

## Release request and answer (in memory, per call)

- `FileRequest`: `file_id`, `total_chars`, `spans`, `partial`. A passage is `partial` (may be cut short); excerpts are all or nothing.
- `SpanRelease`: `end` (shown up to here), `reason` when it stops before the span does.
- `FileRelease`: the spans' answers, and the ranges already received when the document's share is used up.

## Reasons, longest-lasting first

`file_allowance` → `monthly_allowance` → `call_allowance`. When several apply, the first is given, so an app is not told to retry in vain. `match_too_long` is decided by the search itself.
