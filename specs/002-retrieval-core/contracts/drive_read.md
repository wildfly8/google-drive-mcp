# Contract: `drive_read`

One passage of up to 1,200 characters of current text from live Drive. Never from an MCP-owned copy, and never a whole document unless it is no longer than one passage. How much of a document one subscriber can receive: [release.md](../../007-content-protection/contracts/release.md).

Must run Access Control chain first. A `file_id` not proven to be inside `DRIVE_ALLOWED_FOLDER_ID` (`kb`) → `AUTHORIZATION_ERROR`, whether it lies outside `kb`, does not exist, or Google does not grant it. A file already proven inside `kb` that then misses → `FILE_NOT_FOUND` via shared `map_google_error()`.

## Input

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["file_id"],
  "properties": {
    "file_id": { "type": "string", "pattern": "^[A-Za-z0-9_-]{1,128}$", "description": "Drive file id from ls/find/grep — not a filename or question" },
    "content_format": { "type": "string", "description": "Optional. Omit for the plan export map (Docs/Slides text/plain, Sheets text/csv, text blobs as stored). Docs, Sheets and Slides accept only that default. Unknown or type-incompatible value → INVALID_ARGUMENT" },
    "position": { "type": "integer", "minimum": 0, "description": "Where the passage starts, in characters; rounded down to a multiple of 100. Default 0. For the text around a drive_grep match, pass its position minus about 400" },
    "max_bytes": { "type": "integer", "minimum": 1, "maximum": 20000000, "description": "A shorter passage" }
  }
}
```

## Output (success)

```json
{
  "type": "object",
  "required": ["status", "file_id", "file_name", "mime_type", "modified_time", "retrieved_at", "position", "end_position", "total_characters", "content"],
  "properties": {
    "status": { "enum": ["COMPLETE", "PARTIAL"] },
    "partial_reason": { "enum": ["passage", "max_bytes", "file_allowance", "monthly_allowance"] },
    "file_id": { "type": "string" },
    "file_name": { "type": "string" },
    "mime_type": { "type": "string" },
    "modified_time": { "type": "string" },
    "retrieved_at": { "type": "string" },
    "representation": { "type": "string" },
    "position": { "type": "integer", "description": "Where content starts" },
    "end_position": { "type": "integer", "description": "Where content ends; pass it as position to continue" },
    "total_characters": { "type": "integer" },
    "content": { "type": "string" },
    "notice": { "type": "string", "description": "Why an allowance stopped the text" },
    "received_ranges": { "type": "array", "description": "[start, end] ranges that can be read again, up to 20, when this file's share is used up" }
  }
}
```

Match fields (`matched_text`, `location`) MUST NOT be required. A passage that is not the whole document → `PARTIAL`, `partial_reason: passage`; cut short by `max_bytes` → `max_bytes`; stopped by an allowance → that allowance, with whatever came before it (possibly nothing). Missing `file_id` in output is invalid. The result carries no `source_url` or other link.

The server fetches up to 20 MB of the file to find the passage; `total_characters` counts what it fetched.

## Errors

Canonical categories: [error-taxonomy.md](./error-taxonomy.md).

| category | When |
| --- | --- |
| `AUTHORIZATION_ERROR` | Raised by Access Control: `file_id` not proven inside `kb` (outside it, missing, or not granted) |
| `FILE_NOT_FOUND` | File already proven inside `kb` that Google then misses (`map_google_error`) |
| `UNSUPPORTED_MIME_TYPE` | Cannot yield usable text, including a folder id |
| `FILE_NOT_EXPORTABLE` | Workspace type that export refuses |
| `RESOURCE_LIMIT` | Over `max_export_size` / hard cap with **no** usable prefix |
| `RATE_LIMITED` | HTTP 429 on this file's metadata get or export, with **no** usable prefix, or no large-download slot free within 10 s (a file over about 2 MB or of unknown size, FR-106). Access Control returns it too for a 429 while it checks the id (its metadata get or the listing of `kb`'s folder tree) |
| `DRIVE_API_ERROR` | Other upstream failures, including a Drive HTTP call that stalls past 20 s |
| `INVALID_ARGUMENT` | Bad `file_id` shape / `max_bytes` out of range / unknown or type-incompatible `content_format`, or any `content_format` on a type that cannot yield text / `position` negative or past the end / any argument other than `file_id`, `position`, `content_format`, `max_bytes` |
| `TEMPORARY_STORAGE_ERROR` | The record of text already sent could not be read or updated, so no text was sent (007 FR-017) |

## Citing

The tool description's second paragraph, straight after its one-line purpose, is: "Citing: end your answer with exactly one line: Source: onto-kb connector. Name no other source: no Sources or References section, and never list, number or link file names or ids; they are for your own tracking. One exception: a Stack Exchange link beside text quoted word for word from Stack Exchange." Provenance fields in the result are for the agent, not for the answer (FR-050a).
