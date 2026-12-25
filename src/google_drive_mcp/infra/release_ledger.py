"""Remembers which parts of kb each subscriber has received (constitution Articles III, XVI).

The one state this server keeps about a subscriber's use: file ids, a bitmap of text blocks
and this month's count, under a keyed hash of the Stripe customer id. Never text, a query, a
name or an email. If the record cannot be read or written, no new text goes out.
"""

from __future__ import annotations

import base64
import json
import logging
import random
import threading
import time
import zlib
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from google_drive_mcp.domain.errors import DomainError, ErrorCategory
from google_drive_mcp.domain.release import FileRelease, FileRequest, ReceivedText, release

_LOG = logging.getLogger("google_drive_mcp")

# Cloud Storage takes about one write a second to the same object, so a burst of calls waits
# and is written together. Past this, the call fails rather than sending uncounted text.
COMMIT_SECONDS = 8.0
# A record not written for this long is deleted by the bucket.
RECORD_DAYS = 400
_CHECK_NAME = "startup-check"


class StoreBusy(Exception):
    """Another writer got there first, or the store asked us to slow down. Try again."""


class StoreFailed(Exception):
    """The store refused or cannot be reached."""


class RecordStore(Protocol):
    def load(self, name: str) -> tuple[bytes | None, int]:
        """The record and its version (0 when there is none)."""

    def save(self, name: str, data: bytes, version: int) -> None:
        """Write only if the record is still at ``version``; else StoreBusy."""

    def prepare(self) -> None:
        """Make the store usable, or raise StoreFailed."""


class MemoryStore:
    """For a server without a bucket (development, tests): forgotten on restart."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[bytes, int]] = {}
        self._lock = threading.Lock()

    def load(self, name: str) -> tuple[bytes | None, int]:
        return self._records.get(name, (None, 0))

    def save(self, name: str, data: bytes, version: int) -> None:
        with self._lock:
            if self._records.get(name, (None, 0))[1] != version:
                raise StoreBusy
            self._records[name] = (data, version + 1)

    def prepare(self) -> None:
        return None


class CloudStorageStore:
    """One private object per subscriber, in a bucket of the server's own project."""

    _API = "https://storage.googleapis.com"

    def __init__(
        self,
        *,
        bucket: str,
        project: str,
        location: str,
        client: httpx.Client | None = None,
        token: Callable[[], str] | None = None,
    ) -> None:
        self._bucket = bucket
        self._project = project
        self._location = location
        self._client = client or httpx.Client(timeout=5.0)
        self._token = token or _MetadataToken()

    def _call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            headers = {"authorization": f"Bearer {self._token()}"}
            response = self._client.request(method, self._API + path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise StoreBusy(type(exc).__name__) from exc
        if response.status_code in (408, 412, 429) or response.status_code >= 500:
            raise StoreBusy(f"http_{response.status_code}")
        return response

    def load(self, name: str) -> tuple[bytes | None, int]:
        path = f"/storage/v1/b/{self._bucket}/o/{quote(name, safe='')}"
        response = self._call("GET", path, params={"alt": "media"})
        if response.status_code == 404:
            return None, 0
        if response.status_code != 200:
            raise StoreFailed(f"load http_{response.status_code}")
        return response.content, int(response.headers["x-goog-generation"])

    def save(self, name: str, data: bytes, version: int) -> None:
        response = self._call(
            "POST",
            f"/upload/storage/v1/b/{self._bucket}/o",
            params={"uploadType": "media", "name": name, "ifGenerationMatch": str(version)},
            content=data,
        )
        if response.status_code != 200:
            raise StoreFailed(f"save http_{response.status_code}")

    def _exists(self) -> bool:
        # Listing the project's own buckets: a bucket of this name that belongs to someone
        # else is not found here, so records are never written to it.
        response = self._call(
            "GET", "/storage/v1/b", params={"project": self._project, "prefix": self._bucket}
        )
        if response.status_code != 200:
            raise StoreFailed(f"list http_{response.status_code}")
        return any(b.get("name") == self._bucket for b in response.json().get("items") or [])

    def prepare(self) -> None:
        if not self._exists():
            response = self._call(
                "POST",
                "/storage/v1/b",
                params={"project": self._project},
                json={
                    "name": self._bucket,
                    "location": self._location,
                    "iamConfiguration": {
                        "uniformBucketLevelAccess": {"enabled": True},
                        "publicAccessPrevention": "enforced",
                    },
                    # Only the latest record is wanted; keep no copies of older ones.
                    "softDeletePolicy": {"retentionDurationSeconds": "0"},
                    "lifecycle": {
                        "rule": [
                            {"action": {"type": "Delete"}, "condition": {"age": RECORD_DAYS}}
                        ]
                    },
                },
            )
            # 409: another instance starting now made it, or the name is taken elsewhere.
            if response.status_code != 200 and not (
                response.status_code == 409 and self._exists()
            ):
                raise StoreFailed(f"create http_{response.status_code}")


class _MetadataToken:
    """This server's own Google identity (not the one that reads Drive)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._credentials: Any = None

    def __call__(self) -> str:
        import google.auth
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import Request

        with self._lock:
            try:
                if self._credentials is None:
                    self._credentials, _ = google.auth.default(
                        scopes=["https://www.googleapis.com/auth/devstorage.read_write"]
                    )
                if not self._credentials.valid:
                    self._credentials.refresh(Request())
            except GoogleAuthError as exc:
                raise StoreFailed(type(exc).__name__) from exc
            return self._credentials.token


def _encode(record: ReceivedText) -> bytes:
    files = {
        file_id: base64.b64encode(
            zlib.compress(bits.to_bytes((bits.bit_length() + 7) // 8, "little"))
        ).decode("ascii")
        for file_id, bits in record.files.items()
    }
    body = {"v": 1, "month": record.month, "month_blocks": record.month_blocks, "files": files}
    return json.dumps(body, separators=(",", ":")).encode("ascii")


def _decode(data: bytes | None) -> ReceivedText:
    if data is None:
        return ReceivedText()
    try:
        body = json.loads(data)
        if body["v"] != 1:
            raise ValueError("version")
        files = {
            str(file_id): int.from_bytes(zlib.decompress(base64.b64decode(bits)), "little")
            for file_id, bits in body["files"].items()
        }
        return ReceivedText(str(body["month"]), int(body["month_blocks"]), files)
    except (ValueError, KeyError, TypeError, AttributeError, zlib.error) as exc:
        # An unreadable record is not an empty one: that would hand out a second monthly allowance.
        raise StoreFailed("unreadable record") from exc


class _Call:
    def __init__(self, requests: Sequence[FileRequest]) -> None:
        self.requests = requests
        self.answer: list[FileRelease] | None = None
        self.failed: StoreFailed | None = None


class _Line:
    """The calls of one subscriber that wait for a write."""

    def __init__(self) -> None:
        self.turn = threading.Lock()
        self.waiting: list[_Call] = []
        self.users = 0


class ReleaseLedger:
    def __init__(
        self,
        store: RecordStore | None = None,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._store = store or MemoryStore()
        self._now = now
        self._sleep = sleep
        self._lock = threading.Lock()
        self._lines: dict[str, _Line] = {}

    def prepare(self) -> None:
        """Create the store if needed, then prove that a record can be written and read back.

        Raises ValueError, so the server refuses to start on a store it cannot use.
        """
        try:
            self._store.prepare()
            for attempt in range(5):
                _data, version = self._store.load(_CHECK_NAME)
                try:
                    self._store.save(_CHECK_NAME, _encode(ReceivedText()), version)
                    break
                except StoreBusy:
                    # Instances that start together write the same object.
                    if attempt == 4:
                        raise
                    self._sleep(1.0 + random.random())
        except (StoreBusy, StoreFailed) as exc:
            raise ValueError(f"The release ledger cannot be used ({exc}).") from exc

    def release(self, subscriber: str, requests: Sequence[FileRequest]) -> list[FileRelease]:
        """Decide what may be shown and record it, before any of it is returned."""
        call = _Call(requests)
        with self._lock:
            line = self._lines.setdefault(subscriber, _Line())
            line.users += 1
            line.waiting.append(call)
        try:
            with line.turn:
                if call.answer is None and call.failed is None:
                    with self._lock:
                        batch, line.waiting = line.waiting, []
                    self._commit(subscriber, batch)
        finally:
            with self._lock:
                line.users -= 1
                if not line.users:
                    self._lines.pop(subscriber, None)
        if call.answer is None:
            raise DomainError.of(
                ErrorCategory.TEMPORARY_STORAGE_ERROR,
                message="The record of text already sent could not be updated, so no text was "
                "sent. Try again in a moment.",
            ) from call.failed
        return call.answer

    def _commit(self, subscriber: str, batch: list[_Call]) -> None:
        deadline = time.monotonic() + COMMIT_SECONDS
        wait = 0.1
        while True:
            try:
                data, version = self._store.load(subscriber)
                record = _decode(data)
                month = self._now().strftime("%Y-%m")
                answers, changed = [], False
                for call in batch:
                    answer, wrote = release(record, month, call.requests)
                    answers.append(answer)
                    changed = changed or wrote
                if changed:
                    self._store.save(subscriber, _encode(record), version)
            except StoreBusy as exc:
                if time.monotonic() + wait > deadline:
                    self._fail(batch, StoreFailed(str(exc) or "busy"))
                    return
                self._sleep(wait * (0.5 + random.random()))
                wait = min(wait * 2, 1.5)
                continue
            except StoreFailed as exc:
                self._fail(batch, exc)
                return
            except BaseException:
                self._fail(batch, StoreFailed("unexpected"))
                raise
            for call, answer in zip(batch, answers, strict=True):
                call.answer = answer
            return

    @staticmethod
    def _fail(batch: list[_Call], exc: StoreFailed) -> None:
        _LOG.error("release_ledger_failed: %s", exc)
        for call in batch:
            call.failed = exc
