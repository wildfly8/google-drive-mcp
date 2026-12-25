# Feature Specification: Content Protection (kb is handed out in passages, not files)

**Branch**: `main`

**Spec directory**: `specs/007-content-protection`

**Created**: 2026-12-25

**Status**: Implemented. The first version (constitution v3.0.0) also held each subscriber to 40% of a document for good. The owner removed that on the day it shipped (constitution v4.0.0, T023).

**Input**: User description: "since this MCP server is on monthly subscription model, how to prevent users download all articles from my drive within several months so they no longer need to pay for it? Seems we need a strategy to block any download via MCP route. But our MCP read-only calls are strict full text search and will give back relevant sections, we need to prevent this and only cited some sources title? Is this feature already implemented? If not, update all codebase including SpecKit artifacts with constitution accordingly"

**Constitution**: v4.0.0. **MAJOR** (Article XIV): v3.0.0 added Article XVI and named the release ledger as the one exception in Article III; v4.0.0 removed the lifetime share of a document from Article XVI. Articles III, V, IX, X, XI and XVI bind this spec.

**Bounded Context**: Content Protection (how much document text one subscriber may receive)

**Relationship**: Sits between Retrieval Core (`002`), which finds text, and the wire. It uses the subscriber identity (`scid`) that Paid Subscription (`004`) puts in the access token. It never decides who may call (Access Control, `001`) and never changes which matches exist.

## Clarifications

### Session 2026-12-25

- Q: Was this implemented before? → A: No. `drive_read` returned up to 20 MB of a file in one call, so one afternoon and one month's payment were enough to copy `kb`.
- Q: Should tools return only the titles of sources? → A: No. The AI app writes the answer; the server does not (Article IV). With titles alone it would have nothing from `kb` to answer from, and subscribers would be paying for a list of file names. Tools return short excerpts and passages instead, and the total is limited. (Agent's reading of an ambiguous request.)
- Q: May a subscriber receive more than 40% of a document? → A: Yes (owner decision, 2026-12-25). The share that never came back stopped long-term subscribers, the owner included, from using the documents they ask about most. The owner accepts that a subscriber can in time collect a whole document, and relies on the instruction to the model (FR-013), the mark on results (FR-020) and the terms. The next two answers are the reasoning for the removed share, kept for the record.
- Q: Why not a monthly allowance alone? (Superseded.) → A: The essays in `kb`'s root are about 200 KB together. Any monthly amount that is useful for answering questions is larger than that, and one that comes back each month gives everything away in a few months, which is the owner's worry. So the limit that matters is a share of each document that never comes back.
- Q: What about a subscriber who honestly uses the library for years? (Superseded.) → A: Text already received stays free to receive again, but new text from a document stops at the share. This is the price of the protection, and the number is one constant.
- Q: Why not send the retrieved text only to the AI model and hide it from the user? → A: The server cannot do that. Its result goes to the subscriber's own app, which passes it to the model; the subscriber controls that app, can open the tool result, can ask the model to repeat it, or can use a program with no model at all. MCP has an `audience: ["assistant"]` mark, but it is a hint an app may ignore, so it cannot carry this protection.
- Q: Subscribers use public chat apps such as Claude.ai and ChatGPT, so can they not be kept from the text? → A: Not by this server. They do not control the model, but both apps let them open a tool call and read its full result (OpenAI documents this for ChatGPT; on Claude.ai it is the expandable tool block, and a request to let servers switch it off is open). FR-013 and FR-020 make the text less visible in apps and models that cooperate, and nothing on this server can do more.
- Q: Can copying be made impossible? → A: No. See Known limits.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - No call hands over a document (Priority: P1)

Someone asks for a whole document, by reading it or by searching for patterns that match everything.

**Why this priority**: A subscription is for use of the library through an AI app. One call that returned a file made copying the library an afternoon's work.

**Independent Test**: Read a long document, and search it with `\w+`, `.` and `.{1,500}`. Count the distinct characters each call returned.

**Acceptance Scenarios**:

1. **Given** a 20,000-character document, **When** a subscriber reads it, **Then** one passage of at most 1,200 characters comes back, `PARTIAL` `passage`.
2. **Given** the same document, **When** a subscriber searches with a pattern that matches everything, **Then** the call returns at most 1,200 new characters of it.
3. **Given** a subscriber who has asked about one document for years, **When** they ask about a part they have not seen, **Then** it is returned.
4. **Given** a subscriber who has used the month's allowance, **When** the app reconnects, another app connects or the server restarts, **Then** the allowance does not come back before the next month.

---

### User Story 2 - A normal question is answered as before (Priority: P1)

A subscriber asks a question. The AI app searches, gets excerpts around the matches, reads a longer passage where it needs one, and answers in its own words.

**Why this priority**: Protection that breaks the product protects nothing.

**Independent Test**: Search a distinctive phrase, read the passage around it by `position`, and search the same phrase again.

**Acceptance Scenarios**:

1. **Given** a distinctive phrase, **When** the app searches for it, **Then** the match comes back with the text around it and its `position`.
2. **Given** that position, **When** the app reads there, **Then** it receives a passage of up to 1,200 characters with provenance.
3. **Given** text already received, **When** it is asked for again, **Then** it is returned, whatever allowances are used up.
4. **Given** a file no longer than one passage, **When** it is read, **Then** it is returned whole, `COMPLETE`.

---

### User Story 3 - The app knows that text was withheld (Priority: P1)

When an allowance stops text, the result says so and why, so the app does not report "nothing found" or retry forever.

**Why this priority**: Article X. An unexplained gap would make answers wrong.

**Independent Test**: Use up the month's allowance, then search for a phrase in text not received yet.

**Acceptance Scenarios**:

1. **Given** a match in withheld text, **When** the app searches, **Then** the result is `PARTIAL`, the file is in `withheld` with one reason, and `notice` says it in words. No place, count or text of the withheld match is given.
2. **Given** a used-up month, **When** the app reads new text, **Then** the result is `PARTIAL` `monthly_allowance` and `notice` says when it starts again.

---

### User Story 4 - The limit fails closed (Priority: P1)

The record of what was released cannot be read or written, for any reason.

**Why this priority**: A limit that opens when its store is down is opened by taking the store down.

**Independent Test**: Make the store refuse reads, refuse writes, and return garbage. No document text comes back in any case.

**Acceptance Scenarios**:

1. **Given** a store that cannot be read or written, **When** a tool would return text, **Then** the call fails with `TEMPORARY_STORAGE_ERROR` and no text.
2. **Given** an unreadable record, **When** a tool would return text, **Then** it is not treated as an empty record.
3. **Given** a paid server with no ledger bucket, or one it cannot use, **When** it starts, **Then** it stops, and the running revision keeps serving.

### Edge Cases

- Parallel calls, on one instance or several, together release no more than the month's allowance.
- A search excerpt is all or nothing. A passage may be cut short at the allowance.
- A match longer than 512 characters is not shown (`match_too_long`), so `.*` is not a way to take a paragraph.
- An edit to a document never clears what was received.
- `drive_ls` and `drive_find` return names and metadata only, so they need no allowance.
- A call that returns nothing new writes nothing.

## Requirements *(mandatory)*

### Functional Requirements

#### What leaves the server

- **FR-001**: `drive_read` MUST return one passage of at most 1,200 characters, starting at `position` rounded down to a multiple of 100, with `position`, `end_position` and `total_characters`.
- **FR-002**: A `drive_grep` match MUST carry at most 600 characters of context, at most 200 on each side of the hit, and MUST carry `position`, the hit's character offset in the document. A match longer than 512 characters MUST NOT be shown.
- **FR-003**: Every character of document text in a tool result MUST pass one release decision. A tool called without a ledger MUST still apply the limits of a first call. No parameter, format or error path may return text around it.

#### Allowances

- **FR-004**: No document has a lifetime limit. A subscriber MUST be able to reach every part of a document over several calls, for as long as the subscription lasts. (This replaces the 40% share, T023.)
- **FR-005**: One call MUST NOT add more new text from one document than 5% of it, or 1,200 characters if that is more.
- **FR-006**: One subscriber MUST NOT receive more than 5,000,000 new characters in a calendar month (UTC), over all documents.
- **FR-007**: Text already received MUST be free: it is returned again whatever allowances are used up.
- **FR-008**: The month's allowance (FR-006) MUST NOT come back early with a new token, another app or device, a restart, or an edit. A new month MUST NOT make text already received count again.
- **FR-009**: Allowances MUST be kept per Stripe customer (`scid`), not per token, app or address.
- **FR-010**: Tool calls MUST be limited to 120 a minute and 600 an hour per subscriber on each instance; beyond that `RATE_LIMITED`.

#### Saying so

- **FR-011**: A result with text withheld MUST be `PARTIAL` (unless an earlier reason applies) with one of `call_allowance`, `monthly_allowance`, `match_too_long`, and `notice` MUST say it in words. A passage that is not the whole document is `PARTIAL` `passage`.
- **FR-012**: `drive_grep` MUST name each file with withheld matches once, with one reason, and MUST NOT give a count, a place or any text of them.
- **FR-013**: The server instructions MUST state these limits, tell the app to answer in its own words and to say when text is not available, and MUST NOT invite it to work around them. They MUST tell it that tool results are working material, not to be printed, repeated or translated in full for the user. The descriptions of `drive_read` and `drive_grep` MUST carry the same rule, because an app may not pass the instructions on. `drive_ls` and `drive_find` return no document text, so they do not need it.
- **FR-020**: Every tool result MUST be marked for the model only (MCP `audience: ["assistant"]`). The mark is a hint an app may ignore, so no other requirement here may rely on it.
- **FR-014**: `/subscribe` MUST tell a buyer, before paying, that whole documents are not sent, that copying the library is not allowed, and that new text is limited each month. The public site's terms and privacy pages MUST match.

#### The record

- **FR-015**: The server MUST keep one record per subscriber: document ids, which blocks were received, and this month's count. It MUST NOT hold document text, search patterns, file names, a name, an email or the Stripe id. The record's name MUST be a keyed hash of the Stripe id.
- **FR-016**: The record MUST be updated before the text is returned, and a concurrent change MUST NOT be overwritten.
- **FR-017**: If the record cannot be read, understood or written, no text may be returned (`TEMPORARY_STORAGE_ERROR`).
- **FR-018**: A server with the paywall on MUST NOT start without a ledger it has written to and read from.
- **FR-019**: The store MUST be private and MUST delete a record 400 days after its last write.

### Key Entities

- **Block**: 100 characters of a document's text. A block touched is a block received.
- **Release record**: what one subscriber has received (FR-015).
- **Release decision**: for each span a call wants to return, how much of it may be shown and why it stops.
- **Allowance**: per call and document, and per month.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: No single call returns more than 1,200 new characters of a 20,000-character document, in every attempt the suite plays; and every part of it can be reached over several calls.
- **SC-002**: 0 characters of text are returned when the record cannot be updated.
- **SC-003**: Parallel calls from several instances never exceed the month's allowance.
- **SC-004**: Every required kill in group G15 (spec 006) is killed by the suite.
- **SC-005**: A distinctive search and the passage around it succeed on the first call for a subscriber within the month's allowance.

## Known limits

These are stated so that nobody relies on more than this does.

- **A patient subscriber can copy a document.** There is no lifetime limit. A person or a program that reads a document at every position receives all of it: 17 calls for 20,000 characters. The month's allowance is larger than all the essays in `kb`'s root together (about 200 KB), so it slows a copy of the large archives, not of the essays. The terms forbid copying; the server does not prevent it. The owner accepted this on 2026-12-25 (T023).
- **Instructions are requests.** A model can be talked out of FR-013, an app may not pass it on, and a user can open the tool result in ChatGPT and Claude.ai.
- **Subscribing again as someone new.** A new Stripe customer has a new monthly allowance.
- **What was shown is kept.** A subscriber may save every excerpt they receive.
- **The signing key.** Record names depend on it, so replacing the key starts every record again.
- **The owner's own connector** is a subscriber like any other and has the same limits. The owner reads the documents in Drive.

## Assumptions

- The access token carries `scid` whenever the paywall is on (004).
- 400 days without new text means the subscriber has left.
- The terms on the public site forbid bulk copying; this feature is the technical half of that rule.

## Out of Scope

- Watermarks, or tracing a leaked copy to a subscriber.
- Any limit on file names and metadata.
- Different limits per plan or per folder.
