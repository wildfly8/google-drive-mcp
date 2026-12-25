"""Exact-search adapter: stdlib re for literals, the regex package for regex=true.

A literal cannot backtrack, so it keeps stdlib re. A regular expression runs on
the regex package, whose matching takes a timeout, so a pattern such as
(a|aa)+$ cannot hold a worker past the call's time budget.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from re import _parser as re_parser

import regex as regex_engine

from google_drive_mcp.domain.errors import DomainError, ErrorCategory, invalid_argument

# Text shown on each side of a match, and the most one excerpt may hold.
WINDOW_CHARS = 200
EXCERPT_CHARS = 600
# A longer match is reported without its text. Equal to the longest literal pattern.
MATCH_CHARS_MAX = 512
# The regex package writes out the minimum of every repeat when it compiles
# (about 270 bytes each), so (?:a{65535}){65535} would need terabytes.
MAX_UNROLLED_UNITS = 10_000

_REPEATS = (re_parser.MAX_REPEAT, re_parser.MIN_REPEAT, re_parser.POSSESSIVE_REPEAT)


@dataclass(frozen=True)
class RawMatch:
    matched_text: str
    location: dict
    context: str | None
    # Character offsets in the whole text: the match, then the excerpt around it.
    position: int = 0
    start: int = 0
    end: int = 0

    @property
    def too_long(self) -> bool:
        return self.context is None


class SearchTimeout(TimeoutError):
    """The regex ran out of time; ``found`` holds the matches finished before that."""

    def __init__(self, found: list[RawMatch]) -> None:
        super().__init__("regex search timed out")
        self.found = found


def compile_pattern(
    pattern: str, *, regex: bool, case_sensitive: bool
) -> re.Pattern[str] | regex_engine.Pattern:
    flags = 0 if case_sensitive else re.IGNORECASE
    if not regex:
        return re.compile(re.escape(pattern), flags)
    try:
        # Accept exactly the syntax stdlib re accepts, as before the regex package.
        parsed = re_parser.parse(pattern, flags)
        if _unrolled_units(parsed) > MAX_UNROLLED_UNITS:
            raise invalid_argument(
                "pattern", f"has counted repeats that multiply out past {MAX_UNROLLED_UNITS:,}"
            )
        return regex_engine.compile(
            pattern, regex_engine.IGNORECASE if flags else 0, cache_pattern=False
        )
    except (re.error, regex_engine.error, OverflowError) as exc:
        raise invalid_argument("pattern", f"is not a valid regular expression: {exc}") from exc


def _unrolled_units(node) -> int:
    """Pattern items once the minimum of every repeat is written out."""
    total = 0
    for op, av in node:
        if op in _REPEATS:
            low, _high, body = av
            total += max(low, 1) * _unrolled_units(body)
        else:
            parts = _subpatterns(av)
            total += sum(_unrolled_units(part) for part in parts) if parts else 1
    return total


def _subpatterns(av) -> list:
    if isinstance(av, re_parser.SubPattern):
        return [av]
    if isinstance(av, tuple | list):
        return [part for item in av for part in _subpatterns(item)]
    return []


def search_text(
    text: str,
    compiled: re.Pattern[str] | regex_engine.Pattern,
    *,
    line_oriented: bool,
    context_lines: int,
    remaining: int,
    skip: int = 0,
    timeout: float | None = None,
) -> list[RawMatch]:
    """Up to ``remaining`` matches after the first ``skip``.

    Skipped matches are only counted, never built, so a deep continuation
    cursor costs time proportional to the matches passed over, not memory.

    ``timeout`` bounds the whole search in seconds for a regex package
    pattern; when it runs out, SearchTimeout carries the matches finished so
    far (in line-oriented text, only whole lines).
    """
    finditer = _timed(compiled, timeout)
    found: list[RawMatch] = []
    try:
        if line_oriented:
            _line_matches(text, finditer, context_lines, remaining, skip, found)
        else:
            _window_matches(text, finditer, remaining, skip, found)
    except TimeoutError as exc:
        raise SearchTimeout(found) from exc
    except (re.error, regex_engine.error) as exc:
        raise DomainError.of(ErrorCategory.SEARCH_ERROR) from exc
    except RecursionError as exc:
        raise DomainError.of(ErrorCategory.SEARCH_ERROR) from exc
    return found


def _timed(compiled, timeout: float | None):
    """finditer for ``compiled`` whose calls share one deadline."""
    if timeout is None or not isinstance(compiled, regex_engine.Pattern):
        return compiled.finditer
    deadline = time.monotonic() + timeout

    def left() -> float:
        seconds = deadline - time.monotonic()
        # The regex package reads a negative timeout as none at all.
        if seconds <= 0:
            raise TimeoutError
        return seconds

    def finditer(text: str):
        return compiled.finditer(text, timeout=left())

    return finditer


def _side(length: int) -> int:
    return min(WINDOW_CHARS, (EXCERPT_CHARS - length) // 2)


def _excerpt(text: str, start: int, end: int, lo: int, hi: int, location: dict) -> RawMatch:
    """The match at text[start:end] with the text around it, inside text[lo:hi]."""
    if end - start > MATCH_CHARS_MAX:
        return RawMatch("", location, None, position=start, start=start, end=start)
    side = _side(end - start)
    lo, hi = max(lo, start - side), min(hi, end + side)
    return RawMatch(text[start:end], location, text[lo:hi], position=start, start=lo, end=hi)


def _line_matches(
    text: str, finditer, context_lines: int, remaining: int, skip: int, found: list
) -> None:
    """One match per excerpt: further hits that it already shows only raise occurrences.

    A hit elsewhere on a long line is a match of its own, because the excerpt around the
    first one does not reach it.
    """
    lines = text.splitlines()
    starts: list[int] = []
    offset = 0
    for whole in text.splitlines(keepends=True):
        starts.append(offset)
        offset += len(whole)
    skipped = 0
    for index, line in enumerate(lines):
        # [first hit's span, occurrences], in order. Kept until the line is finished, so a
        # search that runs out of time returns whole lines only.
        groups: list[list] = []
        reach = -1
        for match in finditer(line):
            start, end = match.span()
            if groups and end <= reach:
                groups[-1][2] += 1
                continue
            if len(found) + len(groups) >= remaining + skip - skipped:
                break
            groups.append([start, end, 1])
            reach = end + max(_side(end - start), 0)
        if not groups:
            continue
        lo = starts[max(0, index - context_lines)]
        last = min(len(lines) - 1, index + context_lines)
        hi = starts[last] + len(lines[last])
        base = starts[index]
        for start, end, occurrences in groups:
            if skipped < skip:
                skipped += 1
                continue
            location = {"line": index + 1, "offset": start, "occurrences": occurrences}
            found.append(_excerpt(text, base + start, base + end, lo, hi, location))
        if len(found) >= remaining:
            return


def _window_matches(text: str, finditer, remaining: int, skip: int, found: list) -> None:
    skipped = 0
    for match in finditer(text):
        if skipped < skip:
            skipped += 1
            continue
        start, end = match.span()
        found.append(_excerpt(text, start, end, 0, len(text), {"offset": start}))
        if len(found) >= remaining:
            return
