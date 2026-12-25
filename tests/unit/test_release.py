"""The release rules on their own: shares, passages, months (constitution Article XVI)."""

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


def test_a_file_never_gives_more_than_its_share_however_long_a_subscriber_waits():
    record = ReceivedText()
    assert _read_on(record, total=10_000) == 4_000
    for month in range(1, 13):
        _read_on(record, total=10_000, month=f"2027-{month:02d}")
    assert record.files["essay"].bit_count() * 100 == 4_000


def test_text_already_received_is_free_and_changes_nothing():
    record = ReceivedText()
    first, changed = _ask(record, (0, 600))
    assert changed and first.spans[0].reason is None
    for _ in range(50):
        again, changed = _ask(record, (0, 600))
        assert again.spans[0].end == 600 and not changed
    assert record.month_blocks == 6


def test_a_used_up_file_still_shows_what_was_received_and_says_where():
    record = ReceivedText()
    _read_on(record, total=10_000)
    answer, changed = _ask(record, (8_000, 8_300))
    assert answer.spans[0] == type(answer.spans[0])(8_000, PartialReason.file_allowance)
    assert not changed
    assert answer.received == ((0, 4_000),)
    assert _ask(record, (1_000, 1_500))[0].spans[0].end == 1_500


def test_an_excerpt_is_all_or_nothing_and_a_passage_is_cut_short():
    record = ReceivedText(files={"essay": (1 << 38) - 1})  # 3,800 of 4,000 characters used
    excerpt, _ = _ask(record, (5_000, 5_600))
    assert excerpt.spans[0].end == 5_000 and excerpt.spans[0].reason
    passage, _ = _ask(record, (5_000, 6_200), partial=True)
    assert passage.spans[0].end == 5_200
    assert passage.spans[0].reason is PartialReason.file_allowance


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


def test_a_short_file_allows_one_passage():
    record = ReceivedText()
    assert _read_on(record, total=900) == 900
    assert _read_on(ReceivedText(), total=2_000) == PASSAGE_CHARS


def test_an_edited_file_does_not_get_a_new_share():
    record = ReceivedText()
    _read_on(record, total=10_000)
    grown, _ = _ask(record, (9_900, 10_100), total=10_100)
    assert grown.spans[0].reason is PartialReason.file_allowance


def test_a_file_that_shrank_does_not_break_the_ranges():
    record = ReceivedText()
    _read_on(record, total=10_000)
    answer, _ = _ask(record, (4_000, 4_050), total=4_050)
    assert answer.received == ((0, 4_000),)
