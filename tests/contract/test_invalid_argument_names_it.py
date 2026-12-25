"""INVALID_ARGUMENT says which argument is wrong, so the AI chat app can correct the call."""

from __future__ import annotations

import pytest

from google_drive_mcp.mcp.tools import handle_tool

GREP = {"folder_id": "folder-a", "pattern": "idempotency"}


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("drive_ls", {"max_results": 0}, "max_results must be an integer from 1 to 40"),
        ("drive_ls", {"page_token": "x"}, "page_token must be the next_page_token"),
        ("drive_ls", {"folder_id": "a/b"}, "folder_id must be a Drive id"),
        ("drive_ls", {"file_id": "a"}, "drive_ls takes only these arguments: folder_id,"),
        ("drive_find", {"max_results": 41}, "max_results must be an integer from 1 to 40"),
        ("drive_find", {"modified_after": "March"}, "modified_after must be an ISO-8601"),
        ("drive_find", {"modified_before": "March"}, "modified_before must be an ISO-8601"),
        ("drive_read", {"file_id": "a.md"}, "file_id must be a Drive id"),
        ("drive_read", {}, "file_id must be a Drive id"),
        ("drive_read", {"file_id": "nested-doc", "max_bytes": 0}, "max_bytes must be"),
        (
            "drive_read",
            {"file_id": "nested-doc", "content_format": "image/png"},
            "content_format is not available for this file type",
        ),
        ("drive_grep", {**GREP, "pattern": ""}, "pattern must be text of 1 to 512"),
        ("drive_grep", {**GREP, "max_matches": 51}, "max_matches must be"),
        ("drive_grep", {**GREP, "context_lines": 11}, "context_lines must be"),
        ("drive_grep", {**GREP, "file_ids": ["a b"]}, "file_ids must be a Drive id"),
        ("drive_grep", {**GREP, "next_cursor": "nested-doc:x"}, "next_cursor must be"),
        ("drive_grep", {**GREP, "next_cursor": "gone"}, "next_cursor must be"),
        ("drive_grep", {**GREP, "next_cursor": "a", "cursor": "b"}, "cursor must equal"),
        (
            "drive_grep",
            {**GREP, "pattern": "(a{101}){100}", "regex": True},
            "pattern has counted repeats that multiply out past 10,000",
        ),
    ],
)
def test_the_message_names_the_argument(runtime, authz, tool, arguments, expected):
    result = handle_tool(runtime, tool, arguments, authz)
    assert result["category"] == "INVALID_ARGUMENT"
    assert result["message"].startswith(expected)
    assert result["request_id"]


@pytest.mark.parametrize(
    ("pattern", "reason"),
    [
        ("(alpha", "missing ), unterminated subpattern at position 0"),
        ("[a-", "unterminated character set at position 0"),
        ("*a", "nothing to repeat at position 0"),
    ],
)
def test_a_broken_regex_says_what_is_wrong_with_it(runtime, authz, pattern, reason):
    result = handle_tool(runtime, "drive_grep", {**GREP, "pattern": pattern, "regex": True}, authz)
    assert result["category"] == "INVALID_ARGUMENT"
    assert result["message"] == f"pattern is not a valid regular expression: {reason}."


@pytest.mark.parametrize("day", ["2025-01-01", "2025-01-01T00:00:00", "2025-01-01T00:00:00Z"])
def test_a_date_without_a_timezone_is_utc(runtime, authz, day):
    runtime.drive.files["nested-doc"].modified_time = "2024-12-31T23:59:59Z"
    runtime.drive.files["nested-sheet"].modified_time = "2025-01-01T00:00:00Z"
    after = handle_tool(runtime, "drive_find", {"folder_id": "folder-a", "modified_after": day}, authz)
    before = handle_tool(
        runtime, "drive_find", {"folder_id": "folder-a", "modified_before": day}, authz
    )
    after_ids = {c["file"]["id"] for c in after["candidates"]}
    before_ids = {c["file"]["id"] for c in before["candidates"]}
    assert "nested-sheet" in after_ids and "nested-doc" not in after_ids
    assert before_ids == {"nested-doc", "nested-sheet"}
