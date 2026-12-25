# Feature Specification: Content Protection (kb cannot be downloaded through the connector)

**Branch**: `main`

**Spec directory**: `specs/007-content-protection`

**Created**: 2026-12-25

**Status**: Implemented. The numbers in FR-004 to FR-006 and FR-010 are the agent's proposal, committed at the owner's request; the owner has not reviewed them yet (T020).

**Input**: User description: "since this MCP server is on monthly subscription model, how to prevent users download all articles from my drive within several months so they no longer need to pay for it? Seems we need a strategy to block any download via MCP route. But our MCP read-only calls are strict full text search and will give back relevant sections, we need to prevent this and only cited some sources title? Is this feature already implemented? If not, update all codebase including SpecKit artifacts with constitution accordingly"

**Constitution**: v3.0.0. **MAJOR** (Article XIV): this spec needed the amendment that adds Article XVI (the knowledge base is not downloadable) and names the release ledger as the one exception in Article III. Articles III, V, IX, X, XI and XVI bind it.

**Bounded Context**: Content Protection (how much document text one subscriber may receive)

**Relationship**: Sits between Retrieval Core (`002`), which finds text, and the wire. It uses the subscriber identity (`scid`) that Paid Subscription (`004`) puts in the access token. It never decides who may call (Access Control, `001`) and never changes which matches exist.

## Clarifications

### Session 2026-12-25

- Q: Was this implemented before? → A: No. `drive_read` returned up to 20 MB of a file in one call, so one afternoon and one month's payment were enough to copy `kb`.
- Q: Should tools return only the titles of sources? → A: No. The AI app writes the answer; the server does not (Article IV). With titles alone it would have nothing from `kb` to answer from, and subscribers would be paying for a list of file names. Tools return short excerpts and passages instead, and the total is limited. (Agent's reading of an ambiguous request.)
- Q: Why not a monthly allowance alone? → A: The essays in `kb`'s root are about 200 KB together. Any monthly amount that is useful for answering questions is larger than that, and one that comes back each month gives everything away in a few months, which is the owner's worry. So the limit that matters is a share of each document that never comes back.
- Q: What about a subscriber who honestly uses the library for years? → A: Text already received stays free to receive again, but new text from a document stops at the share. This is the price of the protection, and the number is one constant.
- Q: Why not send the retrieved text only to the AI model and hide it from the user? → A: The server cannot do that. Its result goes to the subscriber's own app, which passes it to the model; the subscriber controls that app, can open the tool result, can ask the model to repeat it, or can use a program with no model at all. MCP has an `audience: ["assistant"]` mark, but it is a hint an app may ignore, so it cannot carry this protection.
- Q: Subscribers use public chat apps such as Claude.ai and ChatGPT, so can they not be kept from the text? → A: Not by this server. They do not control the model, but both apps let them open a tool call and read its full result (OpenAI documents this for ChatGPT; on Claude.ai it is the expandable tool block, and a request to let servers switch it off is open). The 40% share stays the protection. FR-013 and FR-020 make the text less visible in apps and models that cooperate.
- Q: Can copying be made impossible? → A: No. See Known limits.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A subscriber cannot take a copy and leave (Priority: P1)

Someone subscribes in order to copy the library, by reading every file from start to end or by searching for patterns that match everything, over as many months as they like.

**Why this priority**: It is the reason for this feature. The subscription has no value if one month's payment buys the library.

**Independent Test**: Play the copier against a document: read at every position, search with `\w+`, `.` and `.{1,500}` through every cursor, in several rounds. Count the distinct characters that came back.

**Acceptance Scenarios**:

1. **Given** a 20,000-character document, **When** a subscriber reads at every position, **Then** at most 40% of it is ever returned, and later reads of the rest are `PARTIAL` `file_allowance` with no content.
2. **Given** the same document, **When** a subscriber searches with patterns that match everything, **Then** the total is at most the same 40%, across reads and searches together.
3. **Given** a subscriber who has used the share, **When** a new month starts, the app reconnects, another app connects, the server restarts, or the document is edited, **Then** the share does not come back.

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

**Independent Test**: Use up a share, then search for a phrase in the withheld part.

**Acceptance Scenarios**:

1. **Given** a match in withheld text, **When** the app searches, **Then** the result is `PARTIAL`, the file is in `withheld` with one reason, and `notice` says it in words. No place, count or text of the withheld match is given.
2. **Given** a passage past the share, **When** the app reads it, **Then** `received_ranges` lists parts it can read again.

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

- Parallel calls, on one instance or several, together release no more than the share.
- A search excerpt is all or nothing. A passage may be cut short at the allowance.
- A match longer than 512 characters is not shown (`match_too_long`), so `.*` is not a way to take a paragraph.
- An edit that makes a document longer raises its share in proportion; an edit never clears what was received.
- `drive_ls` and `drive_find` return names and metadata only, so they need no allowance.
- A call that returns nothing new writes nothing.

## Requirements *(mandatory)*

### Functional Requirements

#### What leaves the server

- **FR-001**: `drive_read` MUST return one passage of at most 1,200 characters, starting at `position` rounded down to a multiple of 100, with `position`, `end_position` and `total_characters`.
- **FR-002**: A `drive_grep` match MUST carry at most 600 characters of context, at most 200 on each side of the hit, and MUST carry `position`, the hit's character offset in the document. A match longer than 512 characters MUST NOT be shown.
- **FR-003**: Every character of document text in a tool result MUST pass one release decision. A tool called without a ledger MUST still apply the limits of a first call. No parameter, format or error path may return text around it.

#### Allowances

- **FR-004**: One subscriber MUST NOT receive more than 40% of a document's 100-character blocks, over the life of the subscription. The share is at least 1,200 characters, so a document of up to 1,200 characters can be received whole.
- **FR-005**: One call MUST NOT add more new text from one document than 5% of it, or 1,200 characters if that is more.
- **FR-006**: One subscriber MUST NOT receive more than 5,000,000 new characters in a calendar month (UTC), over all documents.
- **FR-007**: Text already received MUST be free: it is returned again whatever allowances are used up.
- **FR-008**: The share in FR-004 MUST NOT come back with time, a new month, a new token, another app or device, a restart, or an edit.
- **FR-009**: Allowances MUST be kept per Stripe customer (`scid`), not per token, app or address.
- **FR-010**: Tool calls MUST be limited to 120 a minute and 600 an hour per subscriber on each instance; beyond that `RATE_LIMITED`. This slows working out withheld text from many searches.

#### Saying so

- **FR-011**: A result with text withheld MUST be `PARTIAL` (unless an earlier reason applies) with one of `call_allowance`, `file_allowance`, `monthly_allowance`, `match_too_long`, and `notice` MUST say it in words. A passage that is not the whole document is `PARTIAL` `passage`.
- **FR-012**: `drive_grep` MUST name each file with withheld matches once, with one reason, and MUST NOT give a count, a place or any text of them. `drive_read` past the share MUST list up to 20 ranges that can be read again.
- **FR-013**: The server instructions MUST state these limits, tell the app to answer in its own words and to say when text is not available, and MUST NOT invite it to work around them. They MUST tell it that tool results are working material, not to be printed, repeated or translated in full for the user.
- **FR-020**: Every tool result MUST be marked for the model only (MCP `audience: ["assistant"]`). The mark is a hint an app may ignore, so no other requirement here may rely on it.
- **FR-014**: `/subscribe` MUST tell a buyer, before paying, that the library cannot be downloaded and about how much of each document can be shown. The public site's terms and privacy pages MUST match.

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
- **Allowance**: per call and document, per document, per month.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Reading and searching for everything in a document returns at most 40% of it, in every attack the suite plays.
- **SC-002**: 0 characters of text are returned when the record cannot be updated.
- **SC-003**: Parallel calls from several instances never exceed the share.
- **SC-004**: Every required kill in group G15 (spec 006) is killed by the suite.
- **SC-005**: A distinctive search and the passage around it succeed on the first call for a subscriber who still has a share of that document.

## Known limits

These are stated so that nobody relies on more than this does.

- **Pooling.** Three people with three subscriptions can combine three different shares.
- **Subscribing again as someone new.** A person who cancels and pays again with another email address, in another browser, is a new Stripe customer with a new share. Three such payments could cover a document. Recognizing the payment card would narrow this; the owner decided not to build it (T021).
- **What was shown is kept.** A subscriber may save every excerpt they receive. The share limits how much that is.
- **Inference.** Whether a pattern matches is itself information. A program could test guesses and work out hidden text a few characters at a time. FR-010 and FR-012 make that slow; nothing makes it impossible.
- **Duplicates.** The share is per file. Two files with the same text have two shares.
- **Earlier copies.** Text received before this feature shipped is not in any record.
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
