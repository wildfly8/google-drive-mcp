# Implementation Plan: Content Protection

**Branch**: `main` | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/007-content-protection/spec.md`

## Summary

One pure function decides how much of the text a call found may be shown, against a small record of what this subscriber already received. `drive_read` returns passages and `drive_grep` returns excerpts, and both ask that function before returning anything. The record is one object per subscriber in a private Cloud Storage bucket, written before the text goes out.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: none new. Cloud Storage's JSON API over the `httpx` client already in use, with `google-auth` for the server's own identity (not the identity that reads Drive).

**Storage**: Cloud Storage bucket `<project-id>-onto-kb-ledger`: private, uniform access, public access prevention enforced, no soft delete, objects deleted 400 days after their last write. In-process memory for a server without the paywall (development, tests).

**Testing**: pytest. `tests/unit/test_release.py` (the decision), `tests/unit/test_release_ledger.py` (the store and its failures), `tests/contract/test_not_downloadable.py` (subscribers against the real tools), `tests/contract/test_published_limits.py` (the numbers), required kills group G15.

**Target Platform**: Cloud Run, up to 3 instances, 10 requests each

**Performance Goals**: one object read, and one write when new text is released, per call that returns text. A call that returns none does neither.

**Constraints**: Cloud Storage takes about one write a second to the same object. Calls of one subscriber on one instance are written together; between instances the version check decides and the loser tries again, for up to 8 seconds.

**Scale/Scope**: a record holds one bit per 100 characters: about 48 KB if a subscriber touched all of a 38 MB library, before compression.

### Numbers (`src/google_drive_mcp/domain/release.py`, `mcp/limits.py`)

| Constant | Value | Requirement |
| --- | --- | --- |
| `BLOCK_CHARS` | 100 | FR-007 |
| `PASSAGE_CHARS` | 1,200 | FR-001, FR-005 |
| `CALL_SHARE_PERCENT` | 5 | FR-005 |
| `MONTHLY_CHARS` | 5,000,000 | FR-006 |
| `EXCERPT_CHARS`, `WINDOW_CHARS`, `MATCH_CHARS_MAX` (`infra/exact_search/regex.py`) | 600, 200, 512 | FR-002 |
| `TOOL_CALL_LIMITS` | 120 per minute, 600 per hour | FR-010 |
| `COMMIT_SECONDS`, `RECORD_DAYS` (`infra/release_ledger.py`) | 8, 400 | FR-016, FR-019 |

Changing one is a change to this table and to `test_published_limits.py`, not to the constitution, as long as Article XVI's rules still hold.

## Constitution Check

| Article | Gate |
| --- | --- |
| I. Source of Truth | PASS. The ledger says what was released, never what a document says |
| III. Ephemeral Computation | PASS under the exception v3.0.0 named. No text, pattern or file name is stored |
| IV. Agent Owns the Loop | PASS. The server limits text; it does not answer or judge relevance |
| V. Read-Only | PASS. Nothing in Drive is written. The bucket is outside Drive and uses the server's own identity |
| VII. Authorization | PASS. The release decision runs after the chain and cannot allow what the chain refused |
| VIII. Provenance | PASS. Every excerpt and passage keeps its file id, name and modified time |
| IX. Determinism | PASS. Matches are the same for everyone; what is shown differs and is reported |
| X. Completeness | PASS. Withheld text is `PARTIAL` with a reason, never `EMPTY` or `COMPLETE` |
| XI. Failure Is Informative | PASS. `TEMPORARY_STORAGE_ERROR` for the ledger, `RATE_LIMITED` for the call limit |
| XVI. Passages, Not Files | PASS. This feature implements it |

## Project Structure

```text
src/google_drive_mcp/
├── domain/release.py            # the decision: pure, no I/O
├── infra/release_ledger.py      # the record, its store, batching and retries
├── infra/exact_search/regex.py  # excerpts with their place in the text
├── retrieval/{read,grep}.py     # ask for release before returning text
├── mcp/{tools,server,limits,middleware,tool_schema}.py
├── infra/config.py              # RELEASE_LEDGER_BUCKET, RELEASE_LEDGER_LOCATION
└── infra/mcp_auth/tokens.py     # release_key(): the record's name
scripts/deploy-cloud-run.sh      # sets the two variables
```

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
| --- | --- | --- |
| A persistent record | A monthly allowance across instances, and text already received staying free, have to be remembered | Memory per instance is lost on every restart and deploy; a token claim can be replayed or renewed |
