"""The release rules on their own: passages, excerpts, months (constitution Article XVI)."""

from __future__ import annotations

from google_drive_mcp.domain.operation import PartialReason
from google_drive_mcp.domain.release import (
    MONTHLY_CHARS,
    PASSAGE_CHARS,
    FileRequest,
    ReceivedText,
    release,
)

MONTH = "2026-12"


def _ask(record, *spans, total=10_000, file_id="essay", partial=False, month=MONTH):
    answers, changed = release(record, month, [FileRequest(file_id, total, spans, partial)])
    return answers[0], changed


def _read_on(record, *, total, month=MONTH, file_id="essay"):
    """Characters shown when a caller reads the file from end to end, passage by passage."""
    shown = 0
    for start in range(0, total, PASSAGE_CHARS):
        span = (start, min(total, start + PASSAGE_CHARS))
        answer, _ = _ask(record, span, total=total, partial=True, month=month, file_id=file_id)
        shown += answer.spans[0].end - start
    return shown


def test_a_whole_file_can_be_read_and_stays_free_in_later_months():
    record = ReceivedText()
    assert _read_on(record, total=10_000) == 10_000
    assert record.month_blocks == 100
    assert _read_on(record, total=10_000, month="2027-01") == 10_000
    assert record.month_blocks == 0


def test_text_already_received_is_free_and_changes_nothing():
    record = ReceivedText()
    first, changed = _ask(record, (0, 600))
    assert changed and first.spans[0].reason is None
    for _ in range(50):
        again, changed = _ask(record, (0, 600))
        assert again.spans[0].end == 600 and not changed
    assert record.month_blocks == 6


def test_an_excerpt_is_all_or_nothing_and_a_passage_is_cut_short():
    record = ReceivedText(month=MONTH, month_blocks=MONTHLY_CHARS // 100 - 2)
    excerpt, _ = _ask(record, (5_000, 5_600))
    assert excerpt.spans[0].end == 5_000 and excerpt.spans[0].reason
    passage, _ = _ask(record, (5_000, 6_200), partial=True)
    assert passage.spans[0].end == 5_200
    assert passage.spans[0].reason is PartialReason.monthly_allowance


def test_one_call_adds_a_limited_amount_per_file():
    record = ReceivedText()
    spans = tuple((n * 600, n * 600 + 600) for n in range(6))
    answer, _ = _ask(record, *spans)
    assert [s.reason for s in answer.spans] == [None, None] + [PartialReason.call_allowance] * 4
    # Repeating the call shows the first two again and the next two as well.
    answer, _ = _ask(record, *spans)
    assert [s.reason for s in answer.spans].count(None) == 4


def test_a_long_file_gives_more_per_call():
    answer, _ = _ask(ReceivedText(), *((n * 600, n * 600 + 600) for n in range(50)), total=1_000_000)
    assert all(s.reason is None for s in answer.spans)


def test_the_month_has_its_own_limit_and_starts_again():
    record = ReceivedText(month=MONTH, month_blocks=MONTHLY_CHARS // 100 - 3)
    blocked, _ = _ask(record, (0, 600))
    assert blocked.spans[0].reason is PartialReason.monthly_allowance
    cut, _ = _ask(record, (0, 600), partial=True)
    assert cut.spans[0].end == 300
    assert _ask(record, (0, 600), month="2027-01")[0].spans[0].reason is None
    assert record.month_blocks == 3


def test_a_short_file_allows_one_passage_a_call():
    assert _read_on(ReceivedText(), total=900) == 900
    answer, _ = _ask(ReceivedText(), (0, 2_000), total=2_000, partial=True)
    assert answer.spans[0].end == PASSAGE_CHARS
