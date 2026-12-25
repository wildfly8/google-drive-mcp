"""How much document text one subscriber may receive (constitution Article XVI).

A pure function over a small record: which blocks of which files a subscriber has already
received, and how many characters this month. Every character of document text in a tool
result is asked for here first. Text already received is free to see again, so an allowance
limits what can be copied out of kb, not how often a passage can be used.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from google_drive_mcp.domain.operation import PartialReason

# Text is accounted for in fixed blocks; a block touched is a block received.
BLOCK_CHARS = 100
# Longest passage drive_read returns. Also the least a call, or a small file, always allows.
PASSAGE_CHARS = 1_200
# Share of one file a subscriber can ever receive. It never resets: a share that came back
# each month would hand over the whole file in a few months.
FILE_SHARE_PERCENT = 40
# Share of one file one call can add, so that a broad search does not use up a file at once.
CALL_SHARE_PERCENT = 5
# New characters per subscriber per calendar month (UTC), over all files.
MONTHLY_CHARS = 5_000_000

_PASSAGE_BLOCKS = PASSAGE_CHARS // BLOCK_CHARS
_MONTHLY_BLOCKS = MONTHLY_CHARS // BLOCK_CHARS
_MAX_RANGES = 20


@dataclass
class ReceivedText:
    """One subscriber's record. No text, no queries, no names."""

    month: str = ""
    month_blocks: int = 0
    # file id -> bitmap of the blocks received (bit n is block n).
    files: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class FileRequest:
    """Character spans of one file that a call wants to return.

    ``partial`` spans may be cut short (a passage); others are all or nothing (an excerpt).
    """

    file_id: str
    total_chars: int
    spans: tuple[tuple[int, int], ...]
    partial: bool = False


@dataclass(frozen=True)
class SpanRelease:
    """The text may be shown up to ``end``; ``reason`` says why it stops before the span does."""

    end: int
    reason: PartialReason | None = None


@dataclass(frozen=True)
class FileRelease:
    spans: tuple[SpanRelease, ...]
    # Character ranges this subscriber already has, when the file's own share is used up.
    received: tuple[tuple[int, int], ...] = ()


Release = Callable[[Sequence[FileRequest]], list[FileRelease]]


def _blocks(chars: int) -> int:
    return -(-chars // BLOCK_CHARS)


def file_allowance_blocks(total_chars: int) -> int:
    return max(_PASSAGE_BLOCKS, _blocks(total_chars) * FILE_SHARE_PERCENT // 100)


def call_allowance_blocks(total_chars: int) -> int:
    return max(_PASSAGE_BLOCKS, _blocks(total_chars) * CALL_SHARE_PERCENT // 100)


def release(
    record: ReceivedText, month: str, requests: Sequence[FileRequest]
) -> tuple[list[FileRelease], bool]:
    """Decide each span and note what is released in ``record``.

    Returns the decisions and whether the record changed. ``month`` is YYYY-MM.
    """
    if record.month != month:
        record.month, record.month_blocks = month, 0
    changed = False
    results: list[FileRelease] = []
    for request in requests:
        seen = record.files.get(request.file_id, 0)
        left = {
            PartialReason.monthly_allowance: _MONTHLY_BLOCKS - record.month_blocks,
            PartialReason.file_allowance: (
                file_allowance_blocks(request.total_chars) - seen.bit_count()
            ),
            PartialReason.call_allowance: call_allowance_blocks(request.total_chars),
        }
        # The longest-lasting reason wins, so a host is not told to retry in vain.
        reason_order = (
            PartialReason.file_allowance,
            PartialReason.monthly_allowance,
            PartialReason.call_allowance,
        )
        spans: list[SpanRelease] = []
        added = 0
        for start, end in request.spans:
            first, last = start // BLOCK_CHARS, _blocks(end)
            new = [n for n in range(first, last) if not seen >> n & 1]
            room = max(min(left.values()) - added, 0)
            if len(new) <= room:
                granted, shown, reason = new, end, None
            else:
                reason = next(r for r in reason_order if len(new) > left[r] - added)
                granted = new[:room] if request.partial else []
                shown = max(start, new[room] * BLOCK_CHARS) if request.partial else start
            for n in granted:
                seen |= 1 << n
            added += len(granted)
            spans.append(SpanRelease(shown, reason))
        if added:
            record.files[request.file_id] = seen
            record.month_blocks += added
            changed = True
        used_up = any(s.reason is PartialReason.file_allowance for s in spans)
        results.append(
            FileRelease(tuple(spans), _ranges(seen, request.total_chars) if used_up else ())
        )
    return results, changed


def _ranges(seen: int, total_chars: int) -> tuple[tuple[int, int], ...]:
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    for n in range(seen.bit_length() + 1):
        if seen >> n & 1:
            start = n if start is None else start
        elif start is not None:
            end = min(n * BLOCK_CHARS, total_chars)
            if start * BLOCK_CHARS < end:
                ranges.append((start * BLOCK_CHARS, end))
            start = None
            if len(ranges) == _MAX_RANGES:
                break
    return tuple(ranges)


def release_without_record(requests: Sequence[FileRequest]) -> list[FileRelease]:
    """The limits of a first call. A caller that passes no ledger is still limited."""
    return release(ReceivedText(), "", requests)[0]


_NOTICES = {
    PartialReason.file_allowance: (
        "Some text is not shown: this subscription has received the share of that file that "
        "onto-kb gives out. Passages already received can be read again."
    ),
    PartialReason.monthly_allowance: (
        "Some text is not shown: this subscription has received its amount of new text for "
        "this month. It starts again on the first day of next month (UTC). Passages already "
        "received can be read again."
    ),
    PartialReason.call_allowance: (
        "Some matches are not shown: one call adds a limited amount of new text per file. "
        "Repeat the call for more, or use a more distinctive phrase."
    ),
    PartialReason.match_too_long: (
        "A match longer than one excerpt is not shown. Drop .* at the ends of the regex."
    ),
}


def notice_for(reason: PartialReason) -> str | None:
    return _NOTICES.get(reason)
