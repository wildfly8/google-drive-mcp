---
description: "Task list for Content Protection"
---

# Tasks: Content Protection

**Input**: Design documents from `/specs/007-content-protection/`

## Phase 1: Foundation

- [x] T001 Amend the constitution to v3.0.0: Article XVI, the ledger exception in III, and V, IX, X, XV
- [x] T002 The release decision as a pure function over a record, in `src/google_drive_mcp/domain/release.py`, `tests/unit/test_release.py` (FR-004 to FR-008)
- [x] T003 The ledger and its Cloud Storage store: conditional writes, calls of one subscriber written together, fail closed, start-up check, in `src/google_drive_mcp/infra/release_ledger.py`, `tests/unit/test_release_ledger.py` (FR-015 to FR-019)
- [x] T004 Record name from `scid` with the signing key, in `src/google_drive_mcp/infra/mcp_auth/tokens.py` (FR-009, FR-015)

## Phase 2: US1 and US2, copying stops and questions still work

- [x] T005 [US1] [US2] Excerpts of at most 600 characters that know their place in the text; a hit further along a long line is its own match; matches over 512 characters hidden, in `src/google_drive_mcp/infra/exact_search/regex.py`, `domain/matches.py` (FR-002)
- [x] T006 [US1] [US2] `drive_read` returns one passage from `position`, in `src/google_drive_mcp/retrieval/read.py` (FR-001)
- [x] T007 [US1] Both tools ask for release before returning text, for the token's subscriber, in `src/google_drive_mcp/retrieval/grep.py`, `mcp/tools.py` (FR-003, FR-009)
- [x] T008 [US1] Call limit per subscriber, in `src/google_drive_mcp/mcp/limits.py`, `mcp/middleware.py` (FR-010)
- [x] T009 [US1] Tests that play a copier: every position, match-everything patterns through every cursor, months, reconnecting, parallel calls, in `tests/contract/test_not_downloadable.py` (SC-001, SC-003)

## Phase 3: US3, say what is withheld

- [x] T010 [US3] `withheld`, `notice`, `received_ranges` and the new reasons, in `src/google_drive_mcp/domain/operation.py`, `retrieval/{read,grep}.py` (FR-011, FR-012)
- [x] T011 [US3] Limits in the server instructions and tool descriptions, in `src/google_drive_mcp/mcp/tool_schema.py` (FR-013)
- [x] T012 [US3] Text on `/subscribe`, in `src/google_drive_mcp/infra/billing/routes.py` (FR-014)

## Phase 4: US4, fail closed

- [x] T013 [US4] A paid server needs a ledger it can use, in `src/google_drive_mcp/infra/config.py`, `mcp/server.py` (FR-018)
- [x] T014 [US4] The deploy script names the bucket, in `scripts/deploy-cloud-run.sh`

## Phase 5: Verification and documents

- [x] T015 Pin the numbers, in `tests/contract/test_published_limits.py`
- [x] T016 Propose required kills G15-01 to G15-19 and measure the whole list again (SC-004). G15-12 (reconnecting renews the share) survived at first; `test_connecting_again_or_from_another_app_does_not_renew_the_share` closes it
- [x] T017 Bring 001 to 006, the README, the project status and the agent rule in line

- [x] T022 Mark every result for the model only, and tell the model not to print results, in `src/google_drive_mcp/infra/mcp_auth/chatgpt_compat.py`, `mcp/tool_schema.py`, `tests/contract/test_not_downloadable.py` (FR-013, FR-020). Proposed required kill: G15-20

- [x] T023 Remove the 40% lifetime share (owner decision, 2026-12-25; constitution v4.0.0): `FILE_SHARE_PERCENT`, `file_allowance` and `received_ranges` are gone from `src/google_drive_mcp/domain/{release,operation}.py`, `retrieval/{read,grep}.py`; texts on `/subscribe` and the public site; required kill G15-01 retired (FR-004, FR-008, FR-014)
- [x] T024 The rule not to print results, also in the descriptions of `drive_read` and `drive_grep`, in `src/google_drive_mcp/mcp/tool_schema.py`; test `test_the_tools_that_return_text_say_not_to_show_it` (FR-013)

## Phase 6: Live

- [x] T018 Deployed (8590dce, CI run 51757178439). The new revision started, which it does only after it has made its bucket and written and read a record there (FR-018). A read by a paying subscriber has not been tried from here
- [x] T019 Home, terms and privacy pages on the public site (its commit 997f94d) (FR-014)

## Phase 7: Needs the owner

- [x] T020 The owner was shown the numbers on 2026-12-25 and removed the 40% share; the others stay (T023)

- [x] T021 Closed without building it (owner decision, 2026-12-25). The proposal was: Recognize a returning payer by the card (Stripe's card fingerprint), so that a new email address did not give a new share. It stores one more keyed hash per subscriber and needs a line in the privacy policy
