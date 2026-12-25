"""The ledger: remembered across instances, atomic under load, and closed when it fails."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import parse_qs, unquote

import httpx
import pytest

from google_drive_mcp.domain import release
from google_drive_mcp.domain.errors import DomainError, ErrorCategory
from google_drive_mcp.domain.operation import PartialReason
from google_drive_mcp.domain.release import FileRequest
from google_drive_mcp.infra.release_ledger import (
    CloudStorageStore,
    MemoryStore,
    ReleaseLedger,
    StoreBusy,
    StoreFailed,
)


class FakeStorage:
    """Cloud Storage's JSON API, as far as the ledger uses it."""

    def __init__(self) -> None:
        self.buckets: dict[str, dict] = {}
        self.foreign: set[str] = set()
        self.objects: dict[str, tuple[bytes, int]] = {}
        self.writes = 0
        self.fail_next: list[int] = []
        self.lock = threading.Lock()

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer token"
        query = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        path = request.url.raw_path.decode().split("?")[0]
        with self.lock:
            if self.fail_next:
                return httpx.Response(self.fail_next.pop(0))
            if path == "/storage/v1/b" and request.method == "GET":
                items = [b for n, b in self.buckets.items() if n.startswith(query["prefix"])]
                return httpx.Response(200, json={"items": items} if items else {})
            if path == "/storage/v1/b":
                body = json.loads(request.content)
                if body["name"] in self.buckets or body["name"] in self.foreign:
                    return httpx.Response(409)
                self.buckets[body["name"]] = body
                return httpx.Response(200, json=body)
            if path.startswith("/storage/v1/b/ledger/o/"):
                name = unquote(path.rsplit("/", 1)[1])
                if name not in self.objects:
                    return httpx.Response(404)
                data, generation = self.objects[name]
                return httpx.Response(
                    200, content=data, headers={"x-goog-generation": str(generation)}
                )
            assert path == "/upload/storage/v1/b/ledger/o" and query["uploadType"] == "media"
            current = self.objects.get(query["name"], (b"", 0))[1]
            if int(query["ifGenerationMatch"]) != current:
                return httpx.Response(412)
            self.writes += 1
            self.objects[query["name"]] = (request.content, current + 1000)
            return httpx.Response(200, json={})

    def ledger(self, **kwargs) -> ReleaseLedger:
        store = CloudStorageStore(
            bucket="ledger",
            project="p",
            location="us-central1",
            client=httpx.Client(transport=httpx.MockTransport(self.handler)),
            token=lambda: "token",
        )
        return ReleaseLedger(store, **{"sleep": lambda _s: None, **kwargs})


def _span(start: int, end: int, file_id: str = "essay") -> list[FileRequest]:
    return [FileRequest(file_id, 10_000, ((start, end),))]


def test_a_new_instance_remembers_what_another_released(monkeypatch):
    monkeypatch.setattr(release, "_MONTHLY_BLOCKS", 36)
    storage = FakeStorage()
    storage.ledger().release("sub", [FileRequest("essay", 10_000, ((0, 1_200),))])
    storage.ledger().release("sub", [FileRequest("essay", 10_000, ((1_200, 2_400),))])
    storage.ledger().release("sub", [FileRequest("essay", 10_000, ((2_400, 3_600),))])
    answer = storage.ledger().release("sub", [FileRequest("essay", 10_000, ((3_600, 4_800),))])
    assert answer[0].spans[0].reason is PartialReason.monthly_allowance
    # Another subscriber has an allowance of their own.
    other = storage.ledger().release("other", _span(3_600, 4_800))
    assert other[0].spans[0].reason is None


def test_the_record_holds_no_text_and_no_identity():
    storage = FakeStorage()
    storage.ledger().release("sub", _span(0, 600))
    body = json.loads(storage.objects["sub"][0])
    assert set(body) == {"v", "month", "month_blocks", "files"}
    assert list(body["files"]) == ["essay"]


def test_text_already_received_costs_no_write():
    storage = FakeStorage()
    ledger = storage.ledger()
    ledger.release("sub", _span(0, 600))
    for _ in range(5):
        ledger.release("sub", _span(0, 600))
    assert storage.writes == 1


def test_parallel_calls_on_several_instances_never_exceed_the_allowance(monkeypatch):
    monkeypatch.setattr(release, "_MONTHLY_BLOCKS", 40)
    storage = FakeStorage()
    ledgers = [storage.ledger() for _ in range(3)]

    def ask(n: int) -> bool:
        spans = _span(n * 100, n * 100 + 100)
        return ledgers[n % 3].release("sub", spans)[0].spans[0].reason is None

    with ThreadPoolExecutor(30) as pool:
        shown = sum(pool.map(ask, range(100)))
    assert shown == 40


def test_calls_that_wait_together_are_written_together():
    class SlowStore(MemoryStore):
        saves = 0

        def save(self, name, data, version):
            type(self).saves += 1
            threading.Event().wait(0.05)
            super().save(name, data, version)

    ledger = ReleaseLedger(SlowStore())
    with ThreadPoolExecutor(20) as pool:
        list(pool.map(lambda n: ledger.release("sub", _span(n * 100, n * 100 + 100)), range(20)))
    assert SlowStore.saves < 10
    assert not ledger._lines  # nothing is kept for a subscriber between calls


def test_a_busy_store_is_tried_again():
    storage = FakeStorage()
    storage.fail_next = [503, 429, 412]
    assert storage.ledger().release("sub", _span(0, 600))[0].spans[0].reason is None


@pytest.mark.parametrize("problem", ["refused", "unreadable", "busy"])
def test_no_text_goes_out_when_the_record_cannot_be_updated(problem, monkeypatch):
    monkeypatch.setattr("google_drive_mcp.infra.release_ledger.COMMIT_SECONDS", 0.05)
    storage = FakeStorage()
    if problem == "refused":
        storage.fail_next = [403]
    elif problem == "unreadable":
        storage.objects["sub"] = (b"not a record", 7)
    else:
        storage.fail_next = [503] * 1000
    with pytest.raises(DomainError) as raised:
        storage.ledger(sleep=lambda _s: threading.Event().wait(0.02)).release("sub", _span(0, 600))
    assert raised.value.error.category is ErrorCategory.TEMPORARY_STORAGE_ERROR
    assert "no text was sent" in raised.value.error.message


def test_an_unreachable_store_is_not_an_empty_one():
    def down(_request):
        raise httpx.ConnectError("down")

    store = CloudStorageStore(
        bucket="ledger",
        project="p",
        location="x",
        client=httpx.Client(transport=httpx.MockTransport(down)),
        token=lambda: "token",
    )
    with pytest.raises(StoreBusy):
        store.load("sub")


def test_prepare_makes_a_private_bucket_once_and_proves_it_works():
    storage = FakeStorage()
    storage.ledger().prepare()
    storage.ledger().prepare()
    (bucket,) = storage.buckets.values()
    assert bucket["iamConfiguration"]["publicAccessPrevention"] == "enforced"
    assert bucket["iamConfiguration"]["uniformBucketLevelAccess"] == {"enabled": True}
    assert bucket["lifecycle"]["rule"][0]["condition"] == {"age": 400}
    assert storage.writes == 2


def test_prepare_refuses_a_bucket_that_belongs_to_someone_else():
    storage = FakeStorage()
    storage.foreign.add("ledger")
    with pytest.raises(ValueError, match="release ledger"):
        storage.ledger().prepare()


def test_prepare_refuses_when_the_account_may_not_use_storage():
    storage = FakeStorage()
    storage.fail_next = [403]
    with pytest.raises(ValueError, match="release ledger"):
        storage.ledger().prepare()


def test_the_month_comes_from_the_clock():
    now = [datetime(2026, 12, 31, 23, 59, tzinfo=UTC)]
    store = MemoryStore()
    ledger = ReleaseLedger(store, now=lambda: now[0])
    ledger.release("sub", _span(0, 600))
    now[0] = datetime(2027, 1, 1, tzinfo=UTC)
    ledger.release("sub", _span(600, 700))
    record = json.loads(store.load("sub")[0])
    assert (record["month"], record["month_blocks"]) == ("2027-01", 1)


def test_an_unexpected_error_does_not_leave_waiting_calls_without_an_answer():
    class Broken(MemoryStore):
        def load(self, name):
            raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        ReleaseLedger(Broken()).release("sub", _span(0, 100))


def test_store_failures_are_distinct():
    assert not issubclass(StoreFailed, StoreBusy)
