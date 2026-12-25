"""Metadata filters pushed into Drive files.list. Not a content index.

There is no name filter: Drive's ``name contains`` matches only the start of a name or
a whole word in it, so it would hide files whose names contain the text elsewhere.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ListFilter:
    mime_type: str | None = None
    modified_after: str | None = None
    modified_before: str | None = None
    include_trashed: bool = False
    include_subfolders: bool = False
