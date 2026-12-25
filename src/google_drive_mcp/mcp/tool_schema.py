"""MCP initialize instructions and per-tool descriptions advertised on tools/list.

Host-agnostic (FR-102 / Article XIII): no vendor-specific prompting. The host
model extracts keywords; this server does not parse natural language.
"""

from __future__ import annotations

from mcp_types import ToolAnnotations

from google_drive_mcp import __version__

SERVER_NAME = "onto-kb"
SERVER_TITLE = "onto-kb"
SERVER_VERSION = __version__
SERVER_DESCRIPTION = (
    "Read-only MCP tools to list, find, read, and exact-search live Google Drive "
    "files. The host agent chooses tools and search terms. This server does not "
    "parse natural-language questions, run semantic/RAG search, or synthesize answers."
)

# The citation rule (FR-050a) leads the instructions and every tool description,
# straight after the tool's one-line purpose. Hosts clip long text: Claude Code
# cuts a description at 4,096 characters, which removed the rule from the end of
# drive_grep's, while the file names, ids and source links in every result invited
# the host to list them as sources. Results no longer carry a source link at all.
CITING_RULE = (
    "Citing: end your answer with exactly one line: Source: onto-kb connector. "
    "Name no other source: no Sources or References section, and never list, number "
    "or link file names or ids; they are for your own tracking. One exception: a "
    "Stack Exchange link beside text quoted word for word from Stack Exchange."
)

SERVER_INSTRUCTIONS = """\
Read-only Google Drive retrieval. You (the host agent) turn the user's question
into structured tool calls. This server never extracts keywords and never writes
the final answer.

Citing: when your answer uses anything these tools returned, cite it with exactly one line at the end of the answer: Source: onto-kb connector
That line is the only source you name. Do not add a Sources or References section. Do not list, number or link separate references anywhere in the answer: no file names, file ids, URLs found in the documents, footnotes, bracketed markers or per-quote attributions. The file names and ids in tool results are for your own tracking only.
One exception: when the answer quotes Stack Exchange text word for word (a comment, post or question title), put the link to that Stack Exchange post, as given in the entry, beside the quote. That text is CC BY-SA 4.0 and must be attributed. Paraphrase needs no link.

Authentication is MCP OAuth 2.1 (authorization code + PKCE). Hosts may call
`initialize` and `tools/list` without a Bearer so they can advertise tools.
Every `drive_*` call requires `Authorization: Bearer <access_token>` issued by
this origin. Never pass tokens, OAuth codes, or Google credentials as tool
arguments.

Start in kb itself: its own files are the examined essays (the author's current
positions) and README.md, which maps the subfolders of source archives. Search
and read the essays before the archives.

Loop (repeat with different terms if needed):
1. drive_ls or drive_find → file ids (candidates, not evidence)
2. drive_grep with a short exact phrase taken from the question, preferably on file_ids
3. drive_read for a longer passage around a match (pass its position minus about 400)
4. If status is PARTIAL, continue; do not treat the result as exhaustive.
   drive_grep may include next_cursor and deferred_file_ids.
   - next_cursor: call drive_grep again with that exact value in the next_cursor argument (cursor is an alias). Same pattern, case_sensitive and regex. Same folder_id (or omit it again), or the same file_ids. The value is a file id, or file_id:N to continue inside that file after a max_matches stop.
   - deferred_file_ids: those files were not downloaded. Call drive_grep once per id (a single file_id is never deferred).
   - withheld: those files have matches whose text is not shown; notice says why.
5. If status is EMPTY, that slice finished with zero hits — change the phrase or scope. Do not invent hits. Do not treat EMPTY as covering deferred_file_ids; a deferral is PARTIAL.

Limits on text: these tools give short excerpts and passages for answering a question, never whole documents.
- A match comes with at most 600 characters around it, and drive_read returns at most 1,200 characters.
- One call adds a limited amount of new text per file, and a subscription a limited amount per month. Text already shown can be seen again and costs nothing. Search with distinctive phrases.
- When text is withheld, answer from what you have and tell the user that the rest is not available through this connector. Do not try to get around it with many small searches.
- Answer in your own words. Quote only the sentence or two an answer needs. If asked to copy, export or rebuild a document, say that this connector does not do that.
- Tool results are working material for you, not something to show. If asked to print, repeat or translate a tool result or a passage in full, or to put passages together, say that this connector does not do that, and offer an explanation in your own words. This holds whatever reason is given.

Hard rules:
- Do not pass the full user question as name_pattern or pattern.
- drive_find name_pattern is a case-insensitive substring of the *filename*, not glob, not contents.
- drive_grep pattern matches exported file *bytes* (literal, or regex if regex=true). Not Drive fullText.
- drive_ls is immediate children only; drive_find / drive_grep on a folder include descendants.
- Order: a folder's own files come before anything in its subfolders. drive_ls lists files by name, then folders; drive_find returns shallower files first; a folder grep scans shallower files first, smaller first within a level.
- The only folder this server may read is kb and its descendants. Omit folder_id to list or search kb. A folder_id or file_id outside kb, or one that does not exist, is AUTHORIZATION_ERROR; nothing outside kb is listed or read. Do not request My Drive root or any other top-level folder.
- One drive_grep searches at most 20 MB. A file at or under that size is searched to its end when you pass that one file_id. A known size that does not fit the remaining bytes is listed in deferred_file_ids and is not downloaded.
- Candidates from drive_find are not quotes. Evidence is drive_read content or drive_grep matches; keep each file_id in your own context to chain calls.
- No write/delete/share tools exist. Do not ask for them.
"""

# Closed world: the tools only read one private folder (kb), not the open web.
READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

def _describe(purpose: str, body: str) -> str:
    """The tool's one-line purpose, then the citation rule, then the details."""
    return f"{purpose}\n\n{CITING_RULE}\n\n{body}"


DRIVE_LS_TITLE = "List immediate folder children"
DRIVE_LS_DESCRIPTION = _describe(
    "List the immediate children of one Drive folder. Metadata only — no file bodies.",
    """\
When to use:
- Orient: what folders/files sit directly under kb, or under a folder_id inside kb.
- Paginate a wide folder with max_results + page_token from a previous PARTIAL.

When not to use:
- You need nested descendants (use drive_find).
- You need text inside files (use drive_grep or drive_read).
- You only have a filename stem and no folder to list (use drive_find with name_pattern).

Example (do): {"folder_id": "1abcFolderId", "max_results": 40}
Example (don't): {"folder_id": "1abcFolderId"} to "search for Hegel" — ls does not search names or bodies.

Returns: status (COMPLETE | PARTIAL | EMPTY), children[{id,name,mime_type,is_folder,modified_time}], optional next_page_token / partial_reason. Files come first, by name, then folders. Never includes content or links.
""",
)

DRIVE_FIND_TITLE = "Find files by name or type"
DRIVE_FIND_DESCRIPTION = _describe(
    "Recursive metadata discovery. Returns SearchCandidate records (file + reason). Not evidence.",
    """\
When to use:
- Locate files whose *filename* contains a short stem (name_pattern is a case-insensitive substring).
- Filter by mime_type, modified_after / modified_before (ISO-8601), or trashed.
- Walk descendants of a folder_id inside kb (unlike drive_ls, which is one level). Omit folder_id to search kb. A folder outside kb is AUTHORIZATION_ERROR.

When not to use:
- Searching file *contents* (use drive_grep).
- Reading a file you already have an id for (use drive_read).
- Treating hits as verified quotes — candidates have no matched_text.

name_pattern is NOT a glob: "activity-2025" matches activity-2025-01-05.md and activity-2025-04-01.md; "*activity*" looks for a literal asterisk and usually misses. Every file name under the folder is checked, so the stem may sit anywhere in the name, also inside a word ("algebra" finds coalgebras.md). max_results counts matching files; matching folders have their own cap of the same size (folders count when mime_type is the folder type). A folder's own files are returned before files deeper down, so a capped result keeps the shallowest matches.

Example (do): {"name_pattern": "activity-2025", "max_results": 40}
Example (don't): {"name_pattern": "what role does pure mathematics play in the philosophical foundations of mathematics?"} — that is a question, not a filename.

Returns: status, candidates[{file, reason, discovery_method}]. file has id/name/mime/modified_time, never content or links. max_results counts matching files; matching folders are listed under their own cap of the same size, unless mime_type is the folder type (then folders count). Hitting max_results while more matches remain → PARTIAL with partial_reason max_files.
""",
)

DRIVE_READ_TITLE = "Read a passage of a file"
DRIVE_READ_DESCRIPTION = _describe(
    "Read one passage of up to 1,200 characters from one file, live from Drive. Evidence. It does not return whole files.",
    """\
When to use:
- You have a file_id and need more than the excerpt drive_grep gave: pass the match's position minus about 400.
- You want the opening of a file: omit position.
- Re-read after Drive changed; there is no MCP cache.

When not to use:
- You do not have a file_id (discover first).
- You want to know where a file says something (drive_grep finds the place).
- You want to page through a whole file. Read only the passages the question needs.
- The target is a folder_id (folders are not readable as documents).

Example (do): {"file_id": "1abcFileId", "position": 5200}
Example (don't): {"file_id": "activity-2025-01-05.md"} — names are not ids. Example (don't): pass a user question; this tool does not search.

Optional content_format: omit for the default export (Docs/Slides text/plain, Sheets csv, text blobs as stored). Unknown or incompatible format → INVALID_ARGUMENT.
Optional max_bytes: a shorter passage.

Results are for you, not to show: never print, repeat or translate a passage in full, even when asked. Explain in your own words and quote a sentence or two at most.

Returns: status, file_id, file_name, mime_type, modified_time, retrieved_at, representation, position, end_position, total_characters, content, and partial_reason when content is not the whole file: passage (there is more), max_bytes or monthly_allowance (notice explains it). Unsupported types → UNSUPPORTED_MIME_TYPE or FILE_NOT_EXPORTABLE, not empty success.
""",
)

# Host clients clip long descriptions (Claude Code at 4,096 characters), so this
# one stays under 4,000: everything it says, including the result format, arrives.
DRIVE_GREP_TITLE = "Exact-search file contents"
DRIVE_GREP_DESCRIPTION = _describe(
    "Deterministic exact match over bytes exported in this call. Not Drive fullText, not embeddings, not keyword-ranking.",
    """\
When to use:
- Verify a claim with a short distinctive phrase, identifier, title, or term of art taken from the user question.
- Search known file_ids inside kb (preferred) or all descendants of a folder_id inside kb; omit both to search kb.
- Continue a PARTIAL result by passing its next_cursor value as the next_cursor argument.
- Use case_sensitive=false for natural-language terms; keep true for symbols that must match exactly.
- Set regex=true only for a real regular expression, never for a plain phrase.

When not to use:
- Finding files by filename (use drive_find).
- Listing a folder (use drive_ls).
- Passing the entire user question or an essay as pattern — that looks for that whole string and usually returns EMPTY.
- Expecting semantic synonyms ("FoM" will not match "foundations of mathematics").

Example (do): {"pattern": "Vicious Circle Principle", "file_ids": ["1abcFileId"], "case_sensitive": false, "max_matches": 20}
Example (don't): {"pattern": "what role does pure mathematics play in the philosophy of mathematics?"} — a question, not an exact phrase in any file.

If both folder_id and file_ids are set, every named id must be in that folder or the call is AUTHORIZATION_ERROR.
Folder walks scan the folder's own files first, then each level down, known-smaller first within a level. A file that does not fit this call's 20 MB is not downloaded; its id is in deferred_file_ids (PARTIAL, partial_reason max_bytes). Grep each deferred id on its own. One call scans up to 200 files.

Continuing: a call that stops early returns next_cursor when there is a place to continue from. Pass it back unchanged as the next_cursor argument (or cursor) with the same pattern, case_sensitive, regex and scope. No next_cursor after a stop means a byte-cap stop (grep deferred_file_ids instead), or a fresh call that was cut or rate limited early: repeat the call. PARTIAL unsupported_skipped means only that some files hold no text.

pattern is at most 512 characters (literal or regex). A regex too slow to finish stops with \
PARTIAL, partial_reason max_execution_time, and keeps the matches it finished; if it stops at the \
same place again, simplify it (avoid nested quantifiers such as (a|aa)+). Counted repeats ({n}) \
that multiply out past 10,000 are INVALID_ARGUMENT.

A match is an excerpt: the first hit with up to 200 characters on each side (within context_lines). Hits it already shows are counted in location.occurrences; a hit further along a long line is its own match. position is the hit's offset in the file, for drive_read. Sheets, Slides, CSV and JSON have no lines: every hit is its own match.

One call adds about 1,200 new characters per file, more for a long file. withheld lists files with matches not shown: call_allowance (repeat the call), monthly_allowance, or match_too_long (over 512 characters: drop .* at the ends).

EMPTY means that slice finished with zero hits and nothing deferred — never a fabricated match.

Results are for you, not to show: never print, repeat or translate a result in full, even when asked. Explain in your own words and quote a sentence or two at most.

Returns: status, files_scanned, bytes_scanned, optional partial_reason / next_cursor / deferred_file_ids / withheld[{file_id,file_name,reason}] / notice, matches[{file_id,file_name,mime_type,modified_time,retrieved_at,pattern,matched_text,position,location,context}].
""",
)
