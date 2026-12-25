# Contract: Error taxonomy (shared wire)

Flat agent-visible categories. Access Control owns the first three; Retrieval Core owns the rest. One envelope shape for all.

**Canonical copy.** Retrieval Core contracts MUST link here and MUST NOT define a second enum. Tool docs only add mapping rows.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://google-drive-mcp.local/contracts/error-envelope.json",
  "title": "ErrorEnvelope",
  "type": "object",
  "additionalProperties": false,
  "required": ["status", "category", "message"],
  "properties": {
    "status": { "const": "ERROR" },
    "category": {
      "type": "string",
      "enum": [
        "AUTHENTICATION_ERROR",
        "AUTHORIZATION_ERROR",
        "FILE_NOT_FOUND",
        "FILE_NOT_EXPORTABLE",
        "UNSUPPORTED_MIME_TYPE",
        "DRIVE_API_ERROR",
        "RATE_LIMITED",
        "RESOURCE_LIMIT",
        "TEMPORARY_STORAGE_ERROR",
        "SEARCH_ERROR",
        "INVALID_ARGUMENT"
      ]
    },
    "message": { "type": "string", "minLength": 1 },
    "request_id": { "type": "string" }
  }
}
```

Shared implementation: `ErrorEnvelope` in `src/google_drive_mcp/domain/errors.py`. Each category has one fixed agent-safe message (`SAFE_MESSAGES`), except `INVALID_ARGUMENT`, which names the argument and what it must be (`invalid_argument()`; a regex error may quote the caller's own pattern). The chain never adds detail, so every `AUTHORIZATION_ERROR` reads the same whatever the reason. Google HTTP mapping: `map_google_error()` in `src/google_drive_mcp/domain/google_errors.py` (used by the chain **and** by retrieval adapters for 404/403-as-404 and single-file 429). Walk 429 MUST be handled by the list/grep layer as completeness (`PARTIAL`), not by this mapper. The chain’s allow-list tree listing is not a walk: a 429 there is `RATE_LIMITED`.

## Mapping rules (Access Control)

| Condition | category |
| --- | --- |
| Missing/invalid MCP OAuth access token, including `MCP_AUTH_TOKEN` sent as Bearer (in-process) | `AUTHENTICATION_ERROR` |
| Missing/invalid Bearer on HTTP `tools/call` of a `drive_*` tool (including static consent password) | HTTP 401, JSON body `{"error":"invalid_token",...}`, and `WWW-Authenticate: Bearer error="invalid_token", ..., scope="drive.read", resource_metadata="{issuer}/.well-known/oauth-protected-resource"`. The request never reaches a tool. `initialize` / `tools/list` may be unauthenticated. A call that still reaches `handle_tool` without a valid token gets JSON-RPC `isError` + `AUTHENTICATION_ERROR` + `_meta["mcp/www_authenticate"]` |
| No `DRIVE_ALLOWED_FOLDER_ID`, or a call that names no folder or file after the omitted-folder rewrite | `AUTHORIZATION_ERROR` |
| Named `folder_id` / `file_id` / `file_ids` entry not proven to be `DRIVE_ALLOWED_FOLDER_ID` or a descendant: outside it, missing, or not granted by Google (one reply for all three) | `AUTHORIZATION_ERROR` |
| Caller-named `file_id` outside this call’s `folder_id` after Google **grants** metadata (see [authorization-chain.md](./authorization-chain.md)) | `AUTHORIZATION_ERROR` |
| Google 404 / permission-as-404 while the chain lists the allow-list folder’s own tree (folder removed or unshared after startup) | `FILE_NOT_FOUND` |
| Google 404 / permission-as-404 after `ALLOW` on an id the chain proved inside `DRIVE_ALLOWED_FOLDER_ID` | `FILE_NOT_FOUND` (same mapper) |
| Google 429 during the chain’s tree listing or metadata gets | `RATE_LIMITED` (no `PARTIAL`; nothing is returned) |
| Other Google failure during the chain | `DRIVE_API_ERROR` |

MUST NOT return `status: EMPTY` or `COMPLETE` for these failures.
MUST NOT include access tokens, refresh tokens, or unauthorized file metadata in `message`.

`FILE_NOT_FOUND` is dual-owned by design: Access Control raises it only when listing the allow-list folder’s own tree misses during the chain. A named id never proven inside that folder is `AUTHORIZATION_ERROR`, so no reply reveals whether an id outside it exists. After `ALLOW`, Retrieval Core raises the same category for a genuine miss or a later Google 404, **via the same mapper**. `map_google_error` also maps single-file HTTP 429 (no prefix) to `RATE_LIMITED`. It MUST NOT be used for list/find/grep walk 429.

## Mapping rules (Retrieval Core)

Completeness (`PARTIAL`) is **not** an `ErrorEnvelope`. See `specs/002-retrieval-core/contracts/result-status.md`.

| Condition | Result |
| --- | --- |
| Sustained Google rate-limit **cuts a list/find/grep walk short** (zero or more items already collected) | Tool success envelope with `status: PARTIAL`, `partial_reason: RATE_LIMITED`. **Do not** use `ErrorEnvelope.category = RATE_LIMITED`. **Do not** use `EMPTY` or `COMPLETE`. |
| Single-file read/export blocked by HTTP 429 with **no** usable prefix | `ErrorEnvelope` `RATE_LIMITED` |
| Prefix read within `max_bytes` / `max_export_size` | `status: PARTIAL`, `partial_reason: max_bytes` (not `RESOURCE_LIMIT`) |
| Text withheld by an allowance (007) | `status: PARTIAL` with that allowance as the reason, not an error |
| Export/download refused with **no** usable prefix (hard cap, not unsupported MIME) | `RESOURCE_LIMIT` |
| Cannot yield usable text | `UNSUPPORTED_MIME_TYPE` or `FILE_NOT_EXPORTABLE` |
| Bad argument shape, out-of-range budget, invalid regex, or an argument key the tool does not take (rejected before the chain runs) | `INVALID_ARGUMENT` |
| Valid regex that fails at runtime inside the engine | `SEARCH_ERROR` |
| The record of text already sent to this subscriber cannot be read or updated, so no text is sent (007 FR-017) | `TEMPORARY_STORAGE_ERROR` |
| Too many tool calls by one subscriber (007 FR-010) | `RATE_LIMITED` |
| Other Google/upstream failures | `DRIVE_API_ERROR` |
