# Research: Content Protection

## Decision: no lifetime limit on a document (owner, 2026-12-25)

**Rationale**: The 40% share below was live for about two hours. A subscriber who keeps asking about one essay would reach it and find the rest closed for good while still paying, and the owner is such a subscriber. The owner chose long-term use over protection against a patient copier, and relies on the instruction not to show results.

**What this gives up**: The essays total about 200 KB, far less than the monthly allowance, so a subscriber who reads at every position can collect them all. The instruction binds only a model that follows it, and a script has no model.

**Alternatives considered**: 40% plus 2% of a document for each paid month (offered by the agent; not chosen). A fresh 40% each month (about three months for a whole document; the same outcome as no share, with more to explain).

## Superseded: limit the share of each document, for good

**Rationale**: The essays that carry the library's value total about 200 KB. An AI app answering one question may use 5 to 20 KB. Any monthly amount that allows normal use therefore allows the essays to be copied within weeks. Only a limit per document that never comes back stops copying over months.

**Alternatives considered**: A monthly amount alone (rejected: above). Titles only (rejected: nothing to answer from). Server-written summaries (rejected: Article IV, and a model to run and pay for). A share per document per month (rejected: 40% a month is everything in three months). Detecting copiers by behavior (rejected: AI apps read in ways that look like copying, and a slow copier looks normal).

## Decision: 5% and 1,200 characters (the 40% is superseded)

**Rationale**: An average essay is about 6.8 KB, so 40% is about 2,700 characters: a few excerpts and one or two passages, which is what an answer draws on. A higher share leaves a readable copy. 5% per call keeps one broad search from spending a document's share at once. 1,200 characters is about two paragraphs. These are judgments, not measurements; the owner can change them (T020).

**Alternatives considered**: 25% (rejected: an average essay would allow one passage and little else). 60% (rejected: two subscriptions could cover a whole document).

## Decision: account in fixed blocks of 100 characters

**Rationale**: Overlapping excerpts must not be counted twice, and text already received must be recognized. A bitmap does both in one bit per block. Passages start on a block so they cost only what they show.

**Alternatives considered**: A character count per document (rejected: cannot tell new text from old). Hashes of text (rejected: closer to storing content, and larger).

## Decision: an edit does not reset the record

**Rationale**: If it did, text a subscriber already has would count again after each small correction. Blocks shift when text is inserted, so a little may be counted at the wrong place; that is harmless.

## Decision: Cloud Storage, one object per subscriber

**Rationale**: It is in the same project, costs almost nothing, needs no server, and has a conditional write (`ifGenerationMatch`), which is what several instances need. The runtime account already may create and write buckets through `roles/cloudbuild.builds.builder`, so CI needs no new permission: the server creates its bucket on first start.

**Alternatives considered**: Firestore (rejected: another API and grant). Stripe customer metadata (rejected: small, slow, and mixes billing with use). The browser cookie or the token (rejected: the subscriber holds it). A SQL database (rejected: a server to run).

## Decision: fail closed

**Rationale**: An allowance that opens when its store fails is not an allowance. The cost is that a Cloud Storage outage stops text; names and listings still work.

## Decision: do not say where withheld text is

**Rationale**: A place or a count is itself a piece of the withheld text. A file name and one reason are enough for an honest answer.

## Decision: ask apps and models not to show results

**Rationale**: Subscribers use public chat apps. They do not control the model there, but ChatGPT and Claude.ai both let them open a tool call and read its full result, and MCP gives a server no way to forbid that. The audience mark and the instruction not to print results cost nothing and lower casual copying; no other rule relies on them. The rule is also in the descriptions of the two tools that return text, because a model reads those when it chooses a tool and an app may not pass the server instructions on.

**Alternatives considered**: A model on the server that returns only answers (rejected: Article IV leaves reasoning to the host, the owner would pay for every question, and answers would still need a limit on quoting). Connecting only from ChatGPT and Claude addresses (not done, the owner's decision: it stops simple scripts, but also subscribers on other apps, and the raw result stays visible in both).
