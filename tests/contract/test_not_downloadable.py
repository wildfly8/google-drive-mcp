"""The tools hand out passages, never a file in one call, and a limited amount a month (Article XVI).

Each test plays a subscriber and measures how many of a document's characters reached them.
"""

from __future__ import annotations

import random

import pytest

from fakes.fake_drive import FakeDrive, FakeFile
from google_drive_mcp.domain import release
from google_drive_mcp.infra.config import Settings
from google_drive_mcp.infra.mcp_auth.tokens import mint_access_token
from google_drive_mcp.infra.release_ledger import MemoryStore, ReleaseLedger
from google_drive_mcp.mcp import limits
from google_drive_mcp.mcp.middleware import Runtime
from google_drive_mcp.mcp.tools import handle_tool

WORDS = [
    "axiom", "proof", "category", "functor", "truth", "model", "agent", "causal", "logic",
    "dialectic", "ground", "essence", "relation", "modal", "possible", "necessary", "judgment",
]


def _essay(chars: int, *, seed: int = 1, line_words: int = 120) -> str:
    """Unique-ish prose: long paragraphs, each word numbered so every excerpt is distinct."""
    pick = random.Random(seed)
    out, n = [], 0
    while sum(map(len, out)) < chars:
        words = []
        for _ in range(line_words):
            n += 1
            words.append(f"{pick.choice(WORDS)}{n}")
        out.append(" ".join(words) + ".\n")
    return "".join(out)[:chars]


@pytest.fixture(autouse=True)
def _no_call_limit(monkeypatch):
    # These tests are about how much text comes back, not how fast.
    monkeypatch.setattr(limits, "TOOL_CALL_LIMITS", ((10**9, 60),))


@pytest.fixture
def small_month(monkeypatch):
    """New text per month: 8,000 characters."""
    monkeypatch.setattr(release, "_MONTHLY_BLOCKS", 80)


def _read_all(copier: Copier) -> None:
    for position in range(0, len(copier.text), 1_200):
        copier.call("drive_read", file_id="essay", position=position)


def _bearer(settings: Settings, scid: str) -> str:
    return f"Bearer {mint_access_token(settings, client_id='app', scid=scid)}"


class Copier:
    """Collects every character of a file that any result showed."""

    def __init__(self, runtime: Runtime, text: str, auth: str) -> None:
        self.runtime, self.text, self.auth = runtime, text, auth
        self.have: set[int] = set()

    def call(self, tool: str, **arguments) -> dict:
        result = handle_tool(self.runtime, tool, arguments, self.auth)
        shown = [result.get("content") or ""]
        for match in result.get("matches") or []:
            shown += [match["context"], match["matched_text"]]
        for piece in shown:
            at = self.text.find(piece) if piece else -1
            if at >= 0:
                self.have.update(range(at, at + len(piece)))
        return result

    @property
    def share(self) -> float:
        return len(self.have) / len(self.text)


def _setup(chars: int = 20_000, *, mime: str = "text/markdown", **kwargs):
    text = _essay(chars, **kwargs)
    drive = FakeDrive.sample()
    drive.add(
        FakeFile(id="essay", name="essay.md", mime_type=mime, parents=["folder-a"], content=text)
    )
    settings = Settings.for_tests()
    store = MemoryStore()
    runtime = Runtime(settings=settings, drive=drive, ledger=ReleaseLedger(store))
    return Copier(runtime, text, _bearer(settings, "cus_1")), store


def test_a_subscriber_can_reach_every_part_of_an_essay():
    copier, _ = _setup()
    _read_all(copier)
    assert copier.share == 1.0
    last_word = copier.text.split()[-3]
    found = copier.call("drive_grep", pattern=last_word, file_ids=["essay"])
    assert [m["matched_text"] for m in found["matches"]] == [last_word]
    assert "withheld" not in found


@pytest.mark.parametrize("mime", ["text/markdown", "text/csv"])
@pytest.mark.parametrize("pattern", [r"\w+", r".{1,500}", r"."])
def test_one_search_for_everything_gives_one_passage_worth(mime, pattern):
    copier, _ = _setup(mime=mime)
    result = copier.call(
        "drive_grep", pattern=pattern, regex=True, file_ids=["essay"], context_lines=10
    )
    assert 0 < len(copier.have) <= 1_200
    assert result["status"] == "PARTIAL"


def test_reads_and_searches_use_one_monthly_allowance(small_month):
    copier, store = _setup()
    _read_all(copier)
    assert len(copier.have) == 8_000
    # A restart does not renew it, and neither does a new token from another app.
    copier.runtime = Runtime(
        settings=copier.runtime.settings, drive=copier.runtime.drive, ledger=ReleaseLedger(store)
    )
    token = mint_access_token(copier.runtime.settings, client_id="another-app", scid="cus_1")
    copier.auth = f"Bearer {token}"
    _read_all(copier)
    for word in WORDS:
        copier.call("drive_grep", pattern=word, folder_id="folder-a")
    assert len(copier.have) == 8_000
    assert len(store._records) == 1
    result = copier.call("drive_read", file_id="essay", position=19_000)
    assert (result["status"], result["partial_reason"]) == ("PARTIAL", "monthly_allowance")
    assert result["content"] == "" and "next month" in result["notice"]


def test_searches_alone_stop_at_the_monthly_allowance(small_month):
    copier, _ = _setup()
    for word in copier.text.split()[::20]:
        copier.call("drive_grep", pattern=word, file_ids=["essay"])
    assert 4_000 < len(copier.have) <= 8_000


def test_a_withheld_match_names_the_file_and_nothing_else(small_month):
    copier, _ = _setup()
    _read_all(copier)
    last_word = copier.text.split()[-3]
    result = copier.call("drive_grep", pattern=last_word, file_ids=["essay"])
    assert result["status"] == "PARTIAL"
    assert result["partial_reason"] == "monthly_allowance"
    assert result["matches"] == []
    assert result["withheld"] == [
        {"file_id": "essay", "file_name": "essay.md", "reason": "monthly_allowance"}
    ]


def test_text_already_received_can_be_found_and_read_again(small_month):
    copier, _ = _setup()
    first = copier.call("drive_read", file_id="essay")
    _read_all(copier)
    word = first["content"].split()[20] + " "
    found = copier.call("drive_grep", pattern=word, file_ids=["essay"])
    assert [m["matched_text"] for m in found["matches"]] == [word]
    assert copier.call("drive_read", file_id="essay")["content"] == first["content"]


def test_another_subscriber_has_their_own_allowance(small_month):
    copier, _ = _setup()
    _read_all(copier)
    other = Copier(copier.runtime, copier.text, _bearer(copier.runtime.settings, "cus_2"))
    assert other.call("drive_read", file_id="essay", position=10_000)["content"]


def test_a_position_from_grep_leads_drive_read_to_the_match():
    copier, _ = _setup()
    word = copier.text.split()[900]
    match = copier.call("drive_grep", pattern=word, file_ids=["essay"])["matches"][0]
    assert copier.text[match["position"] :].startswith(word)
    assert len(match["context"]) <= 600 and word in match["context"]
    passage = copier.call("drive_read", file_id="essay", position=match["position"] - 400)
    assert word in passage["content"] and len(passage["content"]) <= 1_200


def test_a_hit_further_along_a_long_line_is_its_own_match():
    drive = FakeDrive.sample()
    line = "needle " + "x" * 900 + " needle and needle"
    drive.add(
        FakeFile(id="long", name="l.md", mime_type="text/markdown", parents=["root"], content=line)
    )
    runtime = Runtime(settings=Settings.for_tests(), drive=drive)
    auth = _bearer(runtime.settings, "cus_1")
    result = handle_tool(runtime, "drive_grep", {"pattern": "needle", "file_ids": ["long"]}, auth)
    assert [m["location"] for m in result["matches"]] == [
        {"line": 1, "offset": 0, "occurrences": 1},
        {"line": 1, "offset": 908, "occurrences": 2},
    ]
    # A cursor counts these matches the same way.
    page = handle_tool(
        runtime,
        "drive_grep",
        {"pattern": "needle", "file_ids": ["long"], "next_cursor": "long:1"},
        auth,
    )
    assert [m["position"] for m in page["matches"]] == [908]


def test_a_match_longer_than_an_excerpt_shows_no_text_and_says_so():
    copier, _ = _setup()
    result = copier.call("drive_grep", pattern=".*axiom.*", regex=True, file_ids=["essay"])
    assert result["matches"] == [] and copier.have == set()
    assert result["partial_reason"] == "match_too_long"
    assert "Drop .*" in result["notice"]


def test_the_shape_of_a_passage():
    copier, _ = _setup()
    result = copier.call("drive_read", file_id="essay", position=5_250)
    assert (result["position"], result["end_position"]) == (5_200, 6_400)
    assert result["total_characters"] == len(copier.text)
    assert result["content"] == copier.text[5_200:6_400]
    short = copier.call("drive_read", file_id="essay", position=5_250, max_bytes=50)
    assert short["content"] == copier.text[5_200:5_250] and short["partial_reason"] == "max_bytes"


@pytest.mark.parametrize("position", [-1, True, "5", 20_000])
def test_a_bad_position_is_named(position):
    copier, _ = _setup()
    result = copier.call("drive_read", file_id="essay", position=position)
    assert result["category"] == "INVALID_ARGUMENT" and "position" in result["message"]


def test_a_tool_called_without_a_ledger_is_still_limited():
    from google_drive_mcp.retrieval.grep import drive_grep
    from google_drive_mcp.retrieval.read import drive_read

    copier, _ = _setup()
    drive = copier.runtime.drive
    assert len(drive_read(drive, file_id="essay")["content"]) == 1_200
    result = drive_grep(drive, pattern=r"\w+", regex=True, file_ids=["essay"])
    assert result["withheld"][0]["reason"] == "call_allowance"
    shown: set[int] = set()
    for match in result["matches"]:
        at = copier.text.index(match["context"])
        shown.update(range(at, at + len(match["context"])))
    assert 0 < len(shown) <= 1_200


def test_a_failed_ledger_sends_no_text():
    copier, _ = _setup()

    class Refusing(MemoryStore):
        def load(self, name):
            from google_drive_mcp.infra.release_ledger import StoreFailed

            raise StoreFailed("no")

    copier.runtime.ledger = ReleaseLedger(Refusing())
    for tool, arguments in (
        ("drive_read", {"file_id": "essay"}),
        ("drive_grep", {"pattern": "axiom", "file_ids": ["essay"]}),
    ):
        result = copier.call(tool, **arguments)
        assert result["category"] == "TEMPORARY_STORAGE_ERROR"
    assert copier.have == set()


def test_too_many_calls_are_refused_per_subscriber(monkeypatch):
    monkeypatch.setattr(limits, "TOOL_CALL_LIMITS", ((3, 60), (600, 3600)))
    copier, _ = _setup()
    answers = [copier.call("drive_ls")["status"] for _ in range(5)]
    assert answers[2] != "ERROR" and answers[3:] == ["ERROR", "ERROR"]
    assert copier.call("drive_ls")["category"] == "RATE_LIMITED"
    other = Copier(copier.runtime, copier.text, _bearer(copier.runtime.settings, "cus_2"))
    assert other.call("drive_ls")["status"] != "ERROR"


async def test_hosts_are_told_not_to_copy(runtime):
    from google_drive_mcp.mcp.server import create_server

    text = create_server(runtime).instructions or ""
    assert "never whole documents" in text
    assert "Answer in your own words" in text
    assert "copy, export or rebuild a document" in text
    assert "print, repeat or translate a tool result" in text


@pytest.mark.parametrize("tool", ["drive_read", "drive_grep"])
async def test_the_tools_that_return_text_say_not_to_show_it(runtime, tool):
    from google_drive_mcp.mcp.server import create_server

    (described,) = [t for t in await create_server(runtime).list_tools() if t.name == tool]
    assert "never print, repeat or translate a" in described.description
    assert "even when asked" in described.description
    # Some hosts clip a description at 4,096 characters.
    assert len(described.description) < 4_000


@pytest.mark.parametrize(
    "tool, arguments",
    [
        ("drive_ls", {}),
        ("drive_find", {"name_pattern": "essay"}),
        ("drive_read", {"file_id": "essay"}),
        ("drive_grep", {"pattern": "axiom", "file_ids": ["essay"]}),
    ],
)
def test_results_are_marked_as_meant_for_the_model(tool, arguments):
    from starlette.testclient import TestClient

    from google_drive_mcp.mcp.server import streamable_app

    copier, _ = _setup()
    call = {"name": tool, "arguments": arguments}
    with TestClient(streamable_app(copier.runtime, json_response=True)) as client:
        answer = client.post(
            "/mcp",
            headers={
                "accept": "application/json, text/event-stream",
                "authorization": copier.auth,
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call},
        ).json()["result"]
    assert [block["annotations"]["audience"] for block in answer["content"]] == [["assistant"]]
    # No unmarked second copy.
    assert "structuredContent" not in answer
    assert not answer.get("isError")


def test_a_paid_server_needs_somewhere_to_remember():
    paid = Settings.for_tests().model_copy(update={"mcp_subscription_required": True})
    with pytest.raises(ValueError, match="RELEASE_LEDGER_BUCKET"):
        paid.require_release_ledger()
    paid.model_copy(
        update={"release_ledger_bucket": "b", "google_cloud_project": "p"}
    ).require_release_ledger()
    Settings.for_tests().require_release_ledger()


def test_the_deploy_names_the_ledger_bucket():
    from pathlib import Path

    script = Path("scripts/deploy-cloud-run.sh").read_text()
    assert "RELEASE_LEDGER_BUCKET=${PROJECT}-onto-kb-ledger" in script


@pytest.fixture
def paid_env(monkeypatch):
    from google_drive_mcp.mcp import server

    for name, value in {
        "MCP_AUTH_TOKEN": "test-token-long-enough-to-sign-jwts-0001",
        "DRIVE_ALLOWED_FOLDER_ID": "1kbFolderIdUsedOnlyInTests000000",
        "MCP_SUBSCRIPTION_REQUIRED": "true",
        "GOOGLE_CLOUD_PROJECT": "p",
        "RELEASE_LEDGER_BUCKET": "p-onto-kb-ledger",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(server, "check_allowed_folder_in_drive", lambda _settings: None)
    return server


def test_the_paid_server_keeps_its_ledger_in_the_bucket(paid_env):
    from google_drive_mcp.infra.release_ledger import CloudStorageStore

    store = paid_env.build_runtime().ledger._store
    assert isinstance(store, CloudStorageStore)
    assert (store._bucket, store._project) == ("p-onto-kb-ledger", "p")


def test_the_server_does_not_start_when_the_ledger_cannot_be_used(paid_env, monkeypatch):
    import uvicorn

    def refuse(_self):
        raise ValueError("The release ledger cannot be used (list http_403).")

    monkeypatch.setattr(ReleaseLedger, "prepare", refuse)
    monkeypatch.setattr(uvicorn, "run", lambda *_a, **_k: pytest.fail("it started"))
    with pytest.raises(SystemExit) as stopped:
        paid_env.main()
    assert "release ledger" in str(stopped.value)


def test_the_paid_server_does_not_start_without_a_ledger_bucket(paid_env, monkeypatch):
    monkeypatch.delenv("RELEASE_LEDGER_BUCKET")
    with pytest.raises(SystemExit) as stopped:
        paid_env.main()
    assert "RELEASE_LEDGER_BUCKET" in str(stopped.value)
