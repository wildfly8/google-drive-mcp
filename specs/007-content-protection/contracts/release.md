# Contract: text allowances in tool results

The tool schemas are in [drive_read](../../002-retrieval-core/contracts/drive_read.md) and [drive_grep](../../002-retrieval-core/contracts/drive_grep.md). This file says what an allowance does to them.

| `partial_reason` | Tool | Meaning | What helps |
| --- | --- | --- | --- |
| `passage` | read | The passage is not the whole document | Another `position` |
| `call_allowance` | grep | This call added all the new text it may for that file | Repeat the call |
| `monthly_allowance` | read, grep | This month's new text is used up | The first day of next month (UTC) |
| `match_too_long` | grep | A match is longer than one excerpt | A narrower regex |

## `drive_read` past the month's allowance

```json
{
  "status": "PARTIAL",
  "partial_reason": "monthly_allowance",
  "file_id": "…", "file_name": "…", "mime_type": "…", "modified_time": "…", "retrieved_at": "…",
  "position": 19500, "end_position": 19500, "total_characters": 20000,
  "content": "",
  "notice": "Some text is not shown: …"
}
```

## `drive_grep` with a withheld match

```json
{
  "status": "PARTIAL",
  "partial_reason": "monthly_allowance",
  "files_scanned": 1, "bytes_scanned": 20000,
  "matches": [],
  "withheld": [{"file_id": "…", "file_name": "…", "reason": "monthly_allowance"}],
  "notice": "Some text is not shown: …"
}
```

## Errors

| Category | When |
| --- | --- |
| `TEMPORARY_STORAGE_ERROR` | The record could not be read or written. No text was sent, and nothing was counted as sent to the app |
| `RATE_LIMITED` | More than 120 calls a minute or 600 an hour for this subscriber on this instance |

## Start-up

With `MCP_SUBSCRIPTION_REQUIRED` on, `RELEASE_LEDGER_BUCKET` and `GOOGLE_CLOUD_PROJECT` must be set. The server lists its project's buckets, creates the bucket if it is missing, and writes `startup-check`. Any failure ends the process with a message that names the step.
