"""Drive list adapter: immediate children and descendant walks via is_within_scope.

Every listing is bounded to one named folder. There is no whole-grant listing,
and a listed child whose parents do not include the listed folder is dropped.
Walk HTTP 429 is completeness (PARTIAL), not map_google_error RATE_LIMITED.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field

from google_drive_mcp.domain.budgets import LIST_WORKERS, Budget
from google_drive_mcp.domain.drive_file import DriveFile
from google_drive_mcp.domain.errors import DomainError, ErrorCategory, invalid_argument
from google_drive_mcp.domain.google_errors import GoogleApiError, map_google_error
from google_drive_mcp.domain.list_filter import ListFilter
from google_drive_mcp.domain.retrieval_scope import RetrievalScope, is_within_scope


@dataclass
class WalkResult:
    files: list[DriveFile] = field(default_factory=list)
    next_page_token: str | None = None
    rate_limited: bool = False
    truncated: bool = False
    more: bool = False
    time_exceeded: bool = False
    # Levels below the walked folder: 1 for its own children. Named files are 0.
    depths: dict[str, int] = field(default_factory=dict)


def _as_file(item: object) -> DriveFile:
    if isinstance(item, DriveFile):
        return item
    if hasattr(item, "metadata_dict"):
        return DriveFile.from_metadata(item.metadata_dict())
    if isinstance(item, dict):
        return DriveFile.from_metadata(item)
    raise TypeError(f"unsupported list item {type(item)}")


def _parent_lookup(drive: object) -> object:
    return drive.parent_lookup


class _Listings:
    """Folder listings, fetched side by side when the Drive port allows it.

    A folder is queued for listing as soon as the walk discovers it, so each level of
    the tree lists at once instead of one folder after another. The walk still takes
    folders in queue order, so what it returns never depends on which listing finishes
    first. A port opts in with ``parallel_listing``; one that does not is listed one
    folder at a time, exactly as before.
    """

    def __init__(
        self,
        drive: object,
        budget: Budget,
        *,
        include_trashed: bool,
        list_filter: ListFilter | None,
    ) -> None:
        self._drive = drive
        self._budget = budget
        self._include_trashed = include_trashed
        self._list_filter = list_filter
        self._futures: dict[str, Future] = {}
        self._pool = (
            ThreadPoolExecutor(max_workers=LIST_WORKERS, thread_name_prefix="list-walk")
            if getattr(drive, "parallel_listing", False)
            else None
        )

    def _list(self, folder_id: str) -> list:
        return self._drive.list_children(
            folder_id=folder_id,
            budget=self._budget,
            include_trashed=self._include_trashed,
            list_filter=self._list_filter,
        )

    def start(self, folder_id: str) -> None:
        if self._pool is not None and folder_id not in self._futures:
            self._futures[folder_id] = self._pool.submit(self._list, folder_id)

    def take(self, folder_id: str) -> list:
        """The folder's listing: the one already started, or listed now."""
        future = self._futures.pop(folder_id, None)
        return self._list(folder_id) if future is None else future.result()

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
        self._futures.clear()


def _children_of(folder_id: str, items: list) -> list[DriveFile]:
    """Keep listed items that really are children of folder_id, files first.

    files.list is answered from Drive's search index; checking the parents it
    returned keeps a stale or over-broad entry out of the result. Drive's
    order is unspecified, so files come before folders, then by name and id:
    a folder's own files are listed first and ls pages stay stable.
    """
    files = [_as_file(item) for item in items]
    kept = [f for f in files if folder_id in f.parents]
    return sorted(kept, key=lambda f: (f.is_folder, f.name.casefold(), f.name, f.id))


def immediate_children(
    drive: object,
    folder_id: str,
    *,
    page_token: str | None = None,
    page_size: int = 40,
    request_id: str | None = None,
) -> WalkResult:
    try:
        raw = drive.list_children(folder_id)
    except GoogleApiError as exc:
        if exc.status == 429:
            return WalkResult(rate_limited=True)
        raise DomainError(map_google_error(exc, request_id=request_id)) from exc
    files = _children_of(folder_id, raw)
    start = 0
    if page_token:
        try:
            start = int(page_token)
        except (TypeError, ValueError) as exc:
            raise invalid_argument(
                "page_token",
                "must be the next_page_token of an earlier drive_ls result",
                request_id=request_id,
            ) from exc
    if start < 0:
        start = 0
    page = files[start : start + page_size]
    end = start + len(page)
    more = end < len(files)
    return WalkResult(
        files=page,
        next_page_token=str(end) if more else None,
        more=more,
        truncated=more,
    )


def walk_files(
    drive: object,
    scope: RetrievalScope,
    budget: Budget,
    *,
    include_trashed: bool = False,
    include_folders: bool = True,
    list_filter: ListFilter | None = None,
    honor_file_cap: bool = True,
    count_folders: bool = True,
    count_listed: bool = True,
    accept: Callable[[DriveFile], bool] | None = None,
    request_id: str | None = None,
) -> WalkResult:
    """BFS descendants (folder scope) or the named files. Never the whole grant.

    Children returned by listing a folder are already inside that folder, so
    the walk does not fetch each child's parents. ``honor_file_cap`` false
    keeps listing until time runs out so a later pass can order the files.
    Folder nodes do not consume ``max_files`` when ``count_folders`` is false.
    ``count_listed`` false leaves the file budget for the caller (grep scans
    an ordered subset of a finished listing). ``depths`` records how far below
    the folder each listed item sits, so callers can put shallower files first.
    ``accept`` drops a listed item the caller does not want before it counts against
    the file cap, so files whose names do not match cannot use up a small
    ``max_results``. Folders are still descended into whether or not they are accepted.
    """
    result = WalkResult()
    lookup = _parent_lookup(drive)

    def consider(file: DriveFile, *, trust: bool, depth: int = 0) -> None:
        if file.trashed and not include_trashed:
            return
        if not trust and not is_within_scope(file.id, scope, lookup):
            return
        if file.is_folder and not include_folders:
            return
        if accept is not None and not accept(file):
            return
        counts = count_folders or not file.is_folder
        if budget.time_exceeded():
            # An in-scope file left out for time is a cut listing, even when it
            # is the last one (the loops only check time before the next item).
            result.time_exceeded = True
            return
        if honor_file_cap and counts and budget.files_exhausted():
            return
        result.files.append(file)
        result.depths.setdefault(file.id, depth)
        if count_listed and counts:
            budget.note_file()

    try:
        if scope.file_ids:
            for fid in scope.file_ids:
                if budget.time_exceeded():
                    result.time_exceeded = True
                    break
                if honor_file_cap and budget.files_exhausted():
                    result.truncated = True
                    break
                meta = drive.get_metadata(fid)
                consider(_as_file(meta), trust=False)
            return result

        if scope.folder_id:
            queue: deque[tuple[str, int]] = deque([(scope.folder_id, 0)])
            seen: set[str] = set()
            listings = _Listings(
                drive, budget, include_trashed=include_trashed, list_filter=list_filter
            )
            try:
                while queue:
                    if budget.time_exceeded():
                        result.time_exceeded = True
                        break
                    if honor_file_cap and budget.files_exhausted():
                        result.truncated = True
                        break
                    folder, level = queue.popleft()
                    if folder in seen:
                        continue
                    seen.add(folder)
                    listed = listings.take(folder)
                    children = _children_of(folder, listed)
                    # The flag rides on the listing itself when the port sets it, so
                    # listings running side by side cannot mix up each other's.
                    cut = getattr(listed, "time_exceeded", None)
                    if cut is None:
                        cut = getattr(drive, "list_time_exceeded", False)
                    if cut:
                        result.time_exceeded = True
                    for index, child in enumerate(children):
                        if child.is_folder:
                            queue.append((child.id, level + 1))
                            listings.start(child.id)
                        consider(child, trust=True, depth=level + 1)
                        if honor_file_cap and budget.files_exhausted():
                            if index + 1 < len(children) or queue:
                                result.truncated = True
                            break
                        if budget.time_exceeded():
                            result.time_exceeded = True
                            break
                    if result.time_exceeded:
                        break
            finally:
                listings.close()
            return result

        # Unscoped: the whole Google grant is never listed.
        raise DomainError.of(ErrorCategory.AUTHORIZATION_ERROR, request_id=request_id)
    except GoogleApiError as exc:
        if exc.status == 429:
            result.rate_limited = True
            return result
        raise DomainError(map_google_error(exc, request_id=request_id)) from exc
