"""drive_ls: immediate children of one named folder (never My Drive root by default)."""

from __future__ import annotations

from google_drive_mcp.domain.budgets import Budget
from google_drive_mcp.domain.errors import DomainError, ErrorCategory, invalid_argument
from google_drive_mcp.domain.operation import OperationStatus, PartialReason
from google_drive_mcp.infra.google_drive.list import immediate_children


def drive_ls(
    drive: object,
    *,
    folder_id: str | None = None,
    max_results: int | None = None,
    page_token: str | None = None,
    budget: Budget | None = None,
    request_id: str | None = None,
) -> dict:
    budget = budget or Budget()
    page_size = max_results if max_results is not None else budget.max_files
    if not folder_id:
        raise DomainError.of(ErrorCategory.AUTHORIZATION_ERROR, request_id=request_id)
    target = folder_id
    if budget.time_exceeded():
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.max_execution_time.value,
            "children": [],
        }
    walk = immediate_children(
        drive,
        target,
        page_token=page_token,
        page_size=page_size,
        request_id=request_id,
    )
    children = [f.child_wire() for f in walk.files]
    if walk.rate_limited:
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.RATE_LIMITED.value,
            "children": children,
        }
    if not children and not walk.more and not page_token:
        return {"status": OperationStatus.EMPTY.value, "children": []}
    if walk.more or walk.truncated:
        out = {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.pagination.value,
            "children": children,
        }
        if walk.next_page_token:
            out["next_page_token"] = walk.next_page_token
        return out
    if budget.time_exceeded():
        return {
            "status": OperationStatus.PARTIAL.value,
            "partial_reason": PartialReason.max_execution_time.value,
            "children": children,
        }
    return {"status": OperationStatus.COMPLETE.value, "children": children}


def validate_ls_args(arguments: dict) -> None:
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
    folder_id = arguments.get("folder_id")
    if folder_id is not None:
        from google_drive_mcp.mcp.validation import require_file_id

        require_file_id(folder_id, "folder_id")
    page_token = arguments.get("page_token")
    if page_token is not None:
        try:
            int(page_token)
        except (TypeError, ValueError) as exc:
            raise invalid_argument(
                "page_token", "must be the next_page_token of an earlier drive_ls result"
            ) from exc
