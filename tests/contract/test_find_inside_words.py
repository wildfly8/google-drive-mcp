"""drive_find finds a stem anywhere in a file name, also in the middle of a word.

Drive's ``name contains`` does not: observed live (2026-12-25), it matches the start of a
name or a whole word inside it, so ``coalgebra`` missed a name with ``coalgebras`` further
in and the result said EMPTY. The server therefore never sends the stem to Drive.
"""

from __future__ import annotations

import re

import pytest

from fakes.fake_drive import FOLDER_MIME, FakeDrive, FakeFile
from google_drive_mcp.infra.google_drive.query import files_list_query
from google_drive_mcp.retrieval.find import drive_find

MD = "text/markdown"
COALGEBRAS = "lawvere-f-coalgebras-and-isomorphism.md"
CATEGORIES = "hegel-categories-and-dialectic.md"
PREDICTIVE = "dialectic-of-predictive-processing.md"
DIALECTICS = "marx-dialectics.md"


class DriveNameSearch(FakeDrive):
    """Answers the real files.list query, matching names the way Drive does."""

    def __init__(self) -> None:
        super().__init__()
        self.queries: list[str] = []

    def list_children(self, folder_id, budget=None, *, include_trashed=False, list_filter=None):
        query = files_list_query(folder_id, list_filter, include_trashed=include_trashed) or ""
        self.queries.append(query)
        items = super().list_children(
            folder_id, budget, include_trashed=include_trashed, list_filter=list_filter
        )
        clause = re.search(r"name contains '([^']*)'", query)
        if clause is None:
            return items
        stem = clause.group(1).lower()
        return [
            f
            for f in items
            if f.is_folder
            or f.name.lower().startswith(stem)
            or stem in re.split(r"[^a-z0-9]+", f.name.lower())
        ]


@pytest.fixture
def kb() -> DriveNameSearch:
    drive = DriveNameSearch()
    drive.add(FakeFile(id="kb", name="kb", mime_type=FOLDER_MIME, parents=["root"]))
    drive.add(FakeFile(id="sub", name="archive", mime_type=FOLDER_MIME, parents=["kb"]))
    for name, parent in (
        (COALGEBRAS, "kb"),
        (CATEGORIES, "kb"),
        (PREDICTIVE, "sub"),
        (DIALECTICS, "sub"),
    ):
        drive.add(FakeFile(id=name[:8], name=name, mime_type=MD, parents=[parent]))
    return drive


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("coalgebra", {COALGEBRAS}),
        ("algebra", {COALGEBRAS}),
        ("categor", {CATEGORIES}),
        ("predict", {PREDICTIVE}),
        ("morphism", {COALGEBRAS}),
        ("dialectic", {CATEGORIES, PREDICTIVE, DIALECTICS}),
        ("coalgebras", {COALGEBRAS}),
        ("hegel", {CATEGORIES}),
        ("lawv", {COALGEBRAS}),
    ],
)
def test_a_stem_matches_anywhere_in_the_name(kb, stem: str, expected: set[str]):
    result = drive_find(kb, folder_id="kb", name_pattern=stem)
    assert {c["file"]["name"] for c in result["candidates"]} == expected
    assert result["status"] == "COMPLETE"


def test_a_stem_in_no_name_is_empty(kb):
    assert drive_find(kb, folder_id="kb", name_pattern="kant") == {
        "status": "EMPTY",
        "candidates": [],
    }


def test_a_stem_combines_with_the_filters_drive_does_apply(kb):
    kb.add(FakeFile(id="pdf", name="coalgebras.pdf", mime_type="application/pdf", parents=["sub"]))
    result = drive_find(kb, folder_id="kb", name_pattern="algebra", mime_type="application/pdf")
    assert [c["file"]["id"] for c in result["candidates"]] == ["pdf"]
    assert all("mimeType = 'application/pdf'" in q for q in kb.queries)


def test_the_stem_is_never_sent_to_drive(kb):
    drive_find(kb, folder_id="kb", name_pattern="algebra", mime_type=MD)
    assert len(kb.queries) == 2  # kb and its subfolder
    assert not any("name contains" in q or "algebra" in q for q in kb.queries)
