"""drive_find: recursive candidate discovery (not evidence)."""

from __future__ import annotations

from datetime import UTC, datetime

from google_drive_mcp.domain.budgets import Budget
from google_drive_mcp.domain.candidates import SearchCandidate
from google_drive_mcp.domain.drive_file import FOLDER_MIME, DriveFile
from google_drive_mcp.domain.errors import invalid_argument
from google_drive_mcp.domain.list_filter import ListFilter
from google_drive_mcp.domain.operation import OperationStatus, PartialReason
from google_drive_mcp.domain.retrieval_scope import RetrievalScope
from google_drive_mcp.infra.google_drive.list import walk_files


def _parse_dt(value: str | None, argument: str) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise invalid_argument(
            argument, "must be an ISO-8601 date or time, such as 2025-01-01T00:00:00Z"
        ) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _matches(
    file: DriveFile,
    *,
    name_pattern: str | None,
    mime_type: str | None,
    modified_after: datetime | None,
    modified_before: datetime | None,
    include_trashed: bool,
) -> str | None:
    if file.trashed and not include_trashed:
        return None
    if name_pattern and name_pattern.lower() not in file.name.lower():
        return None
    if mime_type and file.mime_type != mime_type:
        return None
    if modified_after or modified_before:
        try:
            mt = datetime.fromisoformat(file.modified_time.replace("Z", "+00:00"))
        except ValueError:
            return None
        if modified_after and mt < modified_after:
            return None
        if modified_before and mt > modified_before:
            return None
    if name_pattern:
        return "name match"
    if mime_type:
        return "mime filter"
    return "folder descendant" if file.parents else "grant listing"


def drive_find(
    drive: object,
    *,
    name_pattern: str | None = None,
    mime_type: str | None = None,
    folder_id: str | None = None,
    modified_after: str | None = None,
    modified_before: str | None = None,
    trashed: bool = False,
    max_results: int | None = None,
    budget: Budget | None = None,
    request_id: str | None = None,
) -> dict:
    budget = budget or Budget()
    if max_results is not None:
        budget.max_files = min(budget.max_files, max_results)
    after = _parse_dt(modified_after, "modified_after")
    before = _parse_dt(modified_before, "modified_before")
    scope = RetrievalScope.from_tool_args(folder_id=folder_id)
    has_clause = bool(mime_type or modified_after or modified_before)
    list_filter = ListFilter(
        mime_type=mime_type,
        modified_after=after.isoformat() if after else None,
        modified_before=before.isoformat() if before else None,
        include_trashed=trashed,
        include_subfolders=bool(folder_id) and has_clause,
    )
    walk = walk_files(
        drive,
        scope,
        budget,
        include_trashed=trashed,
        list_filter=list_filter,
        honor_file_cap=True,
        count_folders=False,
        accept=lambda f: _matches(
            f,
            name_pattern=name_pattern,
            mime_type=mime_type,
            modified_after=after,
            modified_before=before,
            include_trashed=trashed,
        )
        is not None,
        request_id=request_id,
    )
    candidates: list[SearchCandidate] = []
    # max_results counts matching files, not folders (FR-012), unless the call
    # asks for folders by MIME type. Matching folders get their own cap of the
    # same size, so the response stays bounded. Hitting either cap while more
    # matches remain is PARTIAL.
    folders_count = mime_type == FOLDER_MIME
    counted = 0
    folders_listed = 0
    for file in walk.files:
        reason = _matches(
            file,
            name_pattern=name_pattern,
            mime_type=mime_type,
            modified_after=after,
            modified_before=before,
            include_trashed=trashed,
        )
        if reason is None:
            continue
        if file.is_folder and not folders_count:
            if folders_listed >= budget.max_files:
                walk.truncated = True
                continue
            folders_listed += 1
        else:
            if counted >= budget.max_files:
                walk.truncated = True
                continue
            counted += 1
        candidates.append(SearchCandidate(file=file, reason=reason))

    payload = [c.to_wire() for c in candidates]
    if walk.rate_limited:
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.RATE_LIMITED.value,
            "candidates": payload,
        }
    if walk.time_exceeded:
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.max_execution_time.value,
            "candidates": payload,
        }
    if walk.truncated:
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.max_files.value,
            "candidates": payload,
        }
    if not payload:
        return {"status": OperationStatus.EMPTY.value, "candidates": []}
    return {"status": OperationStatus.COMPLETE.value, "candidates": payload}


def validate_find_args(arguments: dict) -> None:
    from google_drive_mcp.mcp.validation import MAX_RESULTS_MAX, MAX_RESULTS_MIN

    max_results = arguments.get("max_results")
    if max_results is not None and (
        not isinstance(max_results, int)
        or max_results < MAX_RESULTS_MIN
        or max_results > MAX_RESULTS_MAX
    ):
        raise invalid_argument(
            "max_results", f"must be an integer from {MAX_RESULTS_MIN} to {MAX_RESULTS_MAX}"
        )
    for key in ("modified_after", "modified_before"):
        if arguments.get(key):
            _parse_dt(arguments[key], key)
    folder_id = arguments.get("folder_id")
    if folder_id is not None:
        from google_drive_mcp.mcp.validation import require_file_id

        require_file_id(folder_id, "folder_id")
