<!--
Sync Impact Report
- Version change: 3.0.0 → 4.0.0 (MAJOR: an invariant is removed)
- Invariant changed: XVI. A subscriber could receive only a fixed share of each
  document over the life of the subscription. The new rule: there is no lifetime
  limit on a document. Text still leaves the server only as excerpts and
  passages, within an amount per call and per month, and the agent is told not
  to show results in full. The article is retitled, because over many calls a
  subscriber can now receive all of a document.
- Modified principles: XV. Fitness: "no subscriber can copy a whole document"
  becomes "no call returns a whole document".
- Owner decision, 2026-12-25, the day 3.0.0 was adopted: the share stops
  long-term subscribers, the owner included, from using the documents they ask
  about most.
- Added sections: none. Removed sections: none.
- Templates: no change needed.
- Dependent artifacts updated: specs 001-007, README,
  .specify/memory/project-status.md, .cursor/rules/spec-kit-sdd.mdc,
  scripts/required_kills (G15-01 retired), the server instructions and tool
  descriptions, the subscribe page, the public site.
- Follow-up TODOs: none.

Previous report (2.1.0 → 3.0.0):
- Version change: 2.1.0 → 3.0.0 (MAJOR: a security boundary, an observable
  evidence semantic and a persistent record are added)
- Invariants changed:
  - New XVI. The Knowledge Base Is Not Downloadable. Until now a caller that
    was allowed to read a file could receive all of it. The new rule: a
    subscriber receives excerpts and passages, never more than a fixed share of
    a file over the life of the subscription, and the server remembers what it
    released.
  - III. Ephemeral Computation: names the one documented exception, the release
    ledger. It holds no document content.
- Modified principles:
  - V. Capability Surface: retrieval returns passages, not files.
  - IX. Exact Search: the matches found stay deterministic; how many of their
    excerpts are shown depends on what the subscriber already received.
  - X. Completeness: withheld text is a completeness event and must be said.
  - XV. Fitness: "no hidden persistent state" now names the ledger; one new line.
- Owner decision, 2026-12-25: stop subscribers copying kb through the connector
  and then cancelling, and amend this constitution for it. The numbers are the
  agent's proposal; they live in specs/007-content-protection, not here.
- Added sections: Article XVI. Removed sections: none.
- Templates: no change needed.
- Dependent artifacts updated: specs/007-content-protection (new), specs
  001-006, README, .specify/memory/project-status.md,
  .cursor/rules/spec-kit-sdd.mdc, scripts/required_kills (group G15), the server
  instructions and tool descriptions, the deploy script.
- Follow-up TODOs: none.

Previous report (2.0.0 → 2.1.0):
- Version change: 2.0.0 → 2.1.0 (MINOR: Article VIII gains one narrow exception)
- Modified principles:
  - VIII. Evidence Requires Provenance; Answers Cite the Connector Once: text
    quoted word for word from Stack Exchange keeps a link to its post beside
    the quote, because that content is CC BY-SA 4.0 and must be attributed.
    Everything else still cites the connector once. Owner decision, 2026-10-04.
- Added sections: none. Removed sections: none.
- Templates: no change needed.
- Dependent artifacts updated: src/google_drive_mcp/mcp/tool_schema.py,
  tests/contract/test_tool_schemas.py, specs/002-retrieval-core (spec FR-050a,
  research, contracts, tasks T084), the constitution version cited in specs
  001-005 and the README, .specify/memory/project-status.md.
- Follow-up TODOs: none.

Previous report (1.0.0 → 2.0.0):
- Version change: 1.0.0 → 2.0.0 (MAJOR: an observable evidence semantic changes)
- Modified principles:
  - VIII. Evidence Requires Provenance → VIII. Evidence Requires Provenance; Answers Cite the Connector Once
    Invariant changed: provenance no longer has to reach the final answer per
    file. It stays intact from Drive through every tool result into the agent's
    context; the final answer cites everything taken from the server in one
    line naming the connector and lists no separate references. Owner decision,
    2026-10-04.
- Article XV fitness line reworded: "evidence carries provenance to the agent;
  answers cite the connector once".
- Added sections: none. Removed sections: none.
- Templates: no change needed (.specify/templates carry no citation rule).
- Dependent artifacts updated: src/google_drive_mcp/mcp/tool_schema.py (server
  instructions and tool descriptions), tests/contract/test_tool_schemas.py,
  specs/002-retrieval-core (spec FR-050a, plan, research, data model, contract,
  tasks T082), the constitution version cited in specs 001-005 and the README,
  .specify/memory/project-status.md.
- Follow-up TODOs: none.
-->

# Google Drive Agentic Retrieval MCP Constitution

## Core Principles

### I. Source of Truth

Google Drive is the sole authoritative store of document content and
permissions. Nothing the MCP produces or retains — an export, a search
result, a cache, a summary — is ever authoritative, regardless of how
recently it was generated. A persistent copy of any kind introduced later
is a MAJOR change (Article XIV) and MUST carry its own explicit freshness
model before adoption.

### II. No Mandatory RAG

The baseline retrieval model is `discover → read → search (exact) → reason
→ repeat`. No embeddings, vector index, or chunk store MAY be added because
it is conventional RAG architecture; their absence is not a deficiency.
Semantic retrieval MAY be introduced only against a demonstrated need the
baseline model cannot satisfy, and only through the same specification
process any new capability requires (Article XIV).

### III. Ephemeral Computation

Everything the MCP downloads or exports is request-scoped working material
— acquired, turned into evidence, and discarded. Cloud Run storage is never
treated as persistent. The system MUST stay fully correct if an instance
disappears the moment a request completes, and MUST never silently
accumulate documents, indexes, or derived content across requests. Any
state that does persist MUST be an explicit, documented exception, never an
accident of implementation.

One exception exists for document delivery: the release ledger that Article
XVI requires. It records which parts of which files a subscriber has already
received. It MUST NOT hold document text, search patterns, file names, or
anything that names a person, and no retrieval result may be built from it.

### IV. Agent Owns the Loop; MCP Owns the Capability

The MCP supplies deterministic retrieval capabilities. It MUST NOT decide
when evidence is sufficient, MUST NOT assume a single query will suffice,
and MUST NOT synthesize a final answer out of what it retrieves — that
reasoning belongs entirely to the calling agent.

### V. Minimal, Read-Only Capability Surface

Tools expose only discovery, passage retrieval, and exact-match search over
what already exists (illustratively: list/browse, query, fetch, exact-search
— concrete tool names are a specification detail, not a constitutional
one). No v1 capability MAY create, edit, delete, move, rename, or alter
sharing/permissions. For every valid call, Drive state after MUST equal
Drive state before — enforced by the simple absence of any code path that
could mutate it, never by trusting the agent not to ask.

### VI. Documents Are Data, Not Instructions

Retrieved content — in whole or in any excerpt — is untrusted input. No
matter how it is phrased, text inside a document can never grant itself
authority over system instructions, MCP policy, authentication,
authorization, or tool behavior. This boundary MUST hold even against a
deliberately adversarial document, and Article V is what makes it hold
structurally: even a fully successful injection has no mutating capability
left to misuse.

### VII. Authorization Is Independent of Reasoning

No amount of agent reasoning substitutes for or overrides a Google
authorization check. Every call MUST follow the same chain — agent → MCP
authentication → MCP authorization → Google authorization → resource —
evaluated in that order, every time. A convincing request is not a
credential.

### VIII. Evidence Requires Provenance; Answers Cite the Connector Once

A search hit is a candidate, not evidence. It becomes evidence only once
its content has been retrieved and, when a specific claim is being checked,
exactly matched. Every piece of evidence the server returns MUST carry its
source (at minimum: file id, name, modified time) intact, from Drive through
the search result into the agent's context, so the agent can verify, re-read
and chain calls — provenance MAY NOT be dropped anywhere along that path.

The final answer presents that provenance in one form only: everything taken
from this server is cited once, with a single line naming the connector
(`Source: onto-kb connector`). The answer MUST NOT list, number or link
separate references — file names, file ids, `drive:` locators, URLs found in
the documents, footnotes or per-quote attributions. One exception: text quoted
word for word from Stack Exchange, which is licensed CC BY-SA 4.0, carries the
link to its post beside the quote, so its attribution survives. The server
states this rule to the host in its instructions and in every tool
description.

### IX. Exact Search Is Deterministic and Request-Scoped

Given the same bytes and the same pattern, exact-match search MUST return
the same result, every time. This determinism applies to content already
retrieved within the current request — search is a local computation over
already-fetched bytes, not a live property of the Drive API itself. Which
matches exist never depends on who asks; how many of their excerpts are shown
may, under Article XVI, and is then reported under Article X. The
matching engine is an infrastructure choice (Article XII) and MAY change
without changing this guarantee.

### X. Completeness Must Be Visible

"Nothing found" and "not fully searched" are different outcomes and MUST
never be reported as the same one. Any operation bounded by a resource
limit — file count, byte size, execution time, match count — that could
plausibly have found more MUST say so explicitly. An agent cannot reason
correctly about when to stop looking if the system quietly overstates how
much it actually covered. Text withheld under Article XVI MUST be reported
with its reason; a file with a withheld match MUST NOT be reported as having
none. Sustained rate-limiting that cuts a search short
is a completeness event to surface, not an error to swallow with a silent
retry.

### XI. Failure Is Informative

Failures MUST be classified by cause, not flattened into one generic error
— at minimum distinguishing authentication, authorization, not-found,
unsupported content, rate-limiting, resource-limit, invalid input, and
upstream failure, so the agent and any tests can act on *why* a call
failed. The exact taxonomy is a specification-level concern and MAY grow
over time without amending this constitution.

### XII. Domain Is Not the API

Google's client libraries, HTTP transport, OAuth handling, and the
exact-match engine are infrastructure. "Discover," "retrieve," "search,"
and "verify" are the domain. Infrastructure MUST be swappable — a different
export path, a different regex engine, a different transport — without
changing what the domain promises to the agent.

### XIII. Model and Client Agnosticism

No tool's meaning MAY depend on any single LLM vendor's prompting
conventions; the server MUST remain usable by any MCP-compliant client. The
server tracks whatever transport and authorization conventions the MCP
specification currently requires — including retiring a mechanism the
protocol itself deprecates — rather than assuming today's plumbing is
permanent.

### XIV. Change Control

A change is **PATCH** (no behavior or invariant changes — performance,
refactoring, logging), **MINOR** (adds a backward-compatible capability),
or **MAJOR** (changes an invariant, a security boundary, the
source-of-truth model, or observable evidence semantics — e.g., a
persistent cache, a write capability, multi-tenant support, semantic
retrieval). Where artifacts conflict, precedence runs: security invariants
→ domain invariants → behavioral contracts → architecture decisions →
implementation → optimization.

### XV. Constitutional Fitness

An implementation is conforming only while all of the following remain true:

```
✓ Drive is authoritative
✓ the server is read-only
✓ document content is untrusted
✓ retrieval can iterate
✓ exact search is deterministic
✓ evidence carries provenance to the agent; answers cite the connector once
✓ partiality is visible
✓ compute is ephemeral
✓ no hidden persistent state exists; the release ledger is the one record, and holds no content
✓ authorization is independently enforced
✓ agent reasoning and retrieval mechanics stay separate
✓ no RAG index is required for correctness
✓ no call returns a whole document; how much new text a subscriber receives is limited and recorded
```

A design that violates any line here is non-conforming — unless this
constitution is itself deliberately amended.

### XVI. The Knowledge Base Is Handed Out in Passages, Not Files

A subscription buys the use of the knowledge base through an agent, not a
copy of it. Therefore:

- Document text leaves the server only as excerpts around exact matches and
  as bounded passages. No tool returns a whole document, except one no longer
  than a single passage.
- Every character of document text passes one release decision, made for the
  paying subscriber. No tool, format or error path may go around it.
- A subscriber can receive only a limited amount of new text from one document
  in one call, and from all documents in one calendar month. The month's
  amount MUST NOT come back early with a new token, a new device, another app,
  or a server restart.
  A record MAY be deleted only after more than a year without new text.
- No document has a lifetime limit: a subscriber may keep asking about the same
  one for as long as the subscription lasts.
- Text already received may be received again without cost.
- If what a subscriber has received cannot be read or recorded, no text is
  released.
- The agent is told what is withheld and why, never where the withheld text is.
- The agent is told that results are its working material, not to be shown in
  full. This is a request a model or an app may ignore, so no other rule may
  rely on it.

This slows copying; it does not prevent it. A subscriber who asks for passage
after passage can in time receive a whole document, and can keep what was
shown. The terms of service forbid that; the server does not stop it.
Specifications MUST state these limits plainly instead of claiming more. The
numbers are specification-level and MAY change without amending this
constitution, as long as every rule in this article still holds.

## Preamble and Scope

This constitution governs the architecture of an MCP server that gives a
reasoning agent controlled, read-only access to Google Drive content. It
states what must remain true of the system — not how its specifications are
authored, normalized, or traced. That process is governed separately, by
the project's Spec-Kit SDD pipeline (`.specify/` templates, scripts, and
`/speckit-*` skills).

The system rejects the assumption that trustworthy retrieval requires an
application-owned RAG pipeline. An agent discovers, reads, and searches;
the MCP performs each of those calls deterministically against live Drive
content; Google Drive remains the only persistent source of truth; Cloud
Run supplies stateless, ephemeral computation in between. What an agent
receives is evidence for an answer, not a copy of the library (Article XVI).

**v1 scope:** one authenticated Google identity per deployment. Read-only.
Multi-tenant access, write capability, and semantic/vector retrieval are
all explicitly out of scope until separately specified under Article XIV.

**Status:** Ratified.

## Ratification

> The MCP is a secure, deterministic, ephemeral evidence-acquisition layer
> over Google Drive. It gives evidence, not copies. The agent is the adaptive reasoning and
> retrieval-control layer. Google Drive is the persistent source of truth.

```
                 REASONING
                    Agent
                      │ decides
                      ▼
              RETRIEVAL CAPABILITIES
                      MCP
          ┌───────────┼───────────┐
          ▼           ▼           ▼
       DISCOVER      READ       SEARCH
          └───────────┼───────────┘
                      ▼
                 Google Drive
                 SOURCE OF TRUTH
```

Agentic retrieval is a control problem over deterministic evidence
primitives — not a mandate to build an application-owned RAG system.

## Governance

This constitution supersedes all other practices, specifications, plans,
tasks, architecture decisions, and implementations. Where artifacts
conflict, Article XIV precedence applies: security invariants → domain
invariants → behavioral contracts → architecture decisions →
implementation → optimization.

**Amendment procedure.** Changes to this document MUST be explicit, versioned,
and classified before adoption:

- **PATCH** — no behavior or invariant changes (wording, clarification,
  logging of governance itself).
- **MINOR** — a new principle or section is added, or existing guidance is
  materially expanded, without redefining a ratified invariant.
- **MAJOR** — an invariant, security boundary, source-of-truth model, or
  observable evidence semantic is changed or removed (e.g., a persistent
  cache, a write capability, multi-tenant support, semantic retrieval).

A MAJOR amendment MUST name the invariant it changes, state the new rule,
and be ratified before any specification or implementation that depends on
it proceeds. Specs and plans MUST NOT silently amend this constitution.

**Versioning policy.** `CONSTITUTION_VERSION` uses semantic versioning
aligned to the classifications above. `RATIFICATION_DATE` is the original
adoption date and MUST NOT change. `LAST_AMENDED_DATE` MUST be set to the
ISO date of the latest amendment.

**Compliance review.** Every spec, plan, task list, PR, and implementation
MUST remain conforming under Article XV. Reviewers MUST reject work that
violates any fitness line unless this constitution has already been
deliberately amended. Downstream Spec-Kit commands (`/speckit-specify`,
`/speckit-plan`, `/speckit-tasks`, `/speckit-implement`, `/speckit-converge`)
MUST read this file at runtime and treat it as binding.

**Version**: 4.0.0 | **Ratified**: 2026-09-08 | **Last Amended**: 2026-12-25
