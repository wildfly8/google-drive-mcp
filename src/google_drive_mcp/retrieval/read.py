"""drive_read: one passage of live text + provenance. No module-level content cache."""

from __future__ import annotations

from datetime import UTC, datetime

from google_drive_mcp.domain.budgets import Budget
from google_drive_mcp.domain.drive_file import DriveFile
from google_drive_mcp.domain.errors import DomainError, invalid_argument
from google_drive_mcp.domain.google_errors import GoogleApiError, map_google_error
from google_drive_mcp.domain.operation import OperationStatus, PartialReason
from google_drive_mcp.domain.release import (
    BLOCK_CHARS,
    PASSAGE_CHARS,
    FileRequest,
    Release,
    notice_for,
    release_without_record,
)
from google_drive_mcp.infra.google_drive.export import fetch_text, representation_for


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fit_bytes(text: str, max_bytes: int) -> str:
    return text.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")


def drive_read(
    drive: object,
    *,
    file_id: str,
    content_format: str | None = None,
    max_bytes: int | None = None,
    position: int = 0,
    budget: Budget | None = None,
    request_id: str | None = None,
    release: Release = release_without_record,
) -> dict:
    budget = budget or Budget()
    try:
        meta = DriveFile.from_metadata(drive.get_metadata(file_id))
    except GoogleApiError as exc:
        raise DomainError(map_google_error(exc, request_id=request_id)) from exc
    representation = representation_for(meta.mime_type, content_format, name=meta.name)
    exported = fetch_text(
        drive,
        file_id,
        meta.mime_type,
        representation,
        max_bytes=budget.max_bytes_per_file,
        request_id=request_id,
        name=meta.name,
        size=meta.size,
    )
    text, truncated = exported.text, exported.truncated
    budget.note_bytes(len(text.encode("utf-8")))
    total = len(text)
    if position and position >= total:
        raise invalid_argument(
            "position", f"is past the end of the text ({total} characters)", request_id=request_id
        )
    # Whole blocks, so a passage never costs more than it shows.
    start = position - position % BLOCK_CHARS
    end = min(total, start + PASSAGE_CHARS)
    reason = PartialReason.passage
    if max_bytes is not None:
        fitted = start + len(_fit_bytes(text[start:end], max_bytes))
        if fitted < end:
            end, reason = fitted, PartialReason.max_bytes
    answer = release([FileRequest(file_id, total, ((start, end),), partial=True)])[0]
    end, stopped = answer.spans[0].end, answer.spans[0].reason
    reason = stopped or reason
    truncated = truncated or start > 0 or end < total
    retrieved_at = _now()
    result = {
        "status": (
            OperationStatus.PARTIAL.value if truncated else OperationStatus.COMPLETE.value
        ),
        "file_id": meta.id,
        "file_name": meta.name,
        "mime_type": meta.mime_type,
        "modified_time": meta.modified_time,
        "retrieved_at": retrieved_at,
        "representation": exported.representation,
        "position": start,
        "end_position": end,
        "total_characters": total,
        "content": text[start:end],
    }
    if truncated:
        result["partial_reason"] = reason.value
    if stopped is not None:
        result["notice"] = notice_for(stopped)
        if answer.received:
            result["received_ranges"] = [list(r) for r in answer.received]
    return result


def validate_read_args(arguments: dict) -> None:
    from google_drive_mcp.mcp.validation import MAX_BYTES_MAX, MAX_BYTES_MIN, require_file_id

    file_id = arguments.get("file_id")
    require_file_id(file_id, "file_id")

    max_bytes = arguments.get("max_bytes")
    if max_bytes is not None and (
        not isinstance(max_bytes, int)
        or max_bytes < MAX_BYTES_MIN
        or max_bytes > MAX_BYTES_MAX
    ):
        raise invalid_argument(
            "max_bytes", f"must be an integer from {MAX_BYTES_MIN} to {MAX_BYTES_MAX}"
        )

    position = arguments.get("position")
    if position is not None and (
        not isinstance(position, int) or isinstance(position, bool) or position < 0
    ):
        raise invalid_argument("position", "must be an integer of 0 or more")
