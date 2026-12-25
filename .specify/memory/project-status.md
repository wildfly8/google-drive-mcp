# SDD project status

This file is the shared pickup pointer for the next agent. Update it when the
SDD phase changes (specify / plan / tasks / implement / converge).

| Field | Value |
| --- | --- |
| Spec-Kit | Initialized (specify-cli 1.0.4, cursor-agent, bash) |
| Constitution | v4.0.0, amended 2026-12-25: Article XVI, passages instead of files, without a lifetime limit on a document (3.0.0, earlier that day, had one), and the release ledger as the one exception in Article III; before that v2.1.0, 2026-10-04: Article VIII, answers cite the connector in one line (`.specify/memory/constitution.md`) |
| Current phase | Content protection (2026-12-25, 007): `drive_read` returns passages, `drive_grep` excerpts, and a private Cloud Storage ledger keeps each subscriber to a monthly allowance; the 40% lifetime share of a file was removed the same day by the owner (007 T023); required kills re-measured with a new group G15 (220 of 231 killed, 11 by design); recognizing a returning payer by card was declined (007 T021). Before that: launch hardening of the paid service (2026-10-01): cancellation proven end to end (004 T025-T030), launch-gap fixes merged (001 T049-T052, 002 T078-T080, 003 T019-T020, 004 T031-T032); delivery pipeline specified as 005 (CI `test` and `image` on every push, `deploy` of `main` as soon as both pass, with no approval click by the owner's decision (005 FR-005, T024); first pipeline deploy completed in run 17 (6fa3143) after fixes e436ea0 and 6fa3143; deploy actions pinned by commit SHA (005 T021); project identifiers read from Actions secrets, masked in every log line (005 T015); Dependabot updates google-auth 2.58.1, starlette 1.7.0 and uvicorn 0.54.0 merged and deployed one at a time (005 T018); branch rulesets on `main` (005 T017); open items only the optional 005 T019-T020); required kills per invariant listed and measured as 006 (201 of 212 killed at that time, the other 11 by design; two defects found and fixed: log redaction in 34fe4a7, access-check lookups in f222497; the owner's review of the list is open, 006 T009; the runner and mutant definitions are in `scripts/required_kills/`, 006 T010); manual deploys still use `scripts/deploy-cloud-run.sh` from a clean `main` |
| Next command | `/speckit-converge` |
| Feature specs | `specs/001-access-control/spec.md`, `specs/002-retrieval-core/spec.md`, `specs/003-connect-counter/spec.md`, `specs/004-paid-subscription/spec.md`, `specs/005-delivery-pipeline/spec.md`, `specs/006-required-kills/spec.md` (verification: the wrong changes the suite must reject, per invariant; draft for the owner's review, 006 T009), `specs/007-content-protection/spec.md` (how much text a subscriber can receive) |
| Git branch | Spec dirs are documentation ids |
| Implementation | Package in `src/google_drive_mcp/`; paywall is Stripe Checkout $20/month, bound to the browser that started it. Active subscriptions keep any connected AI chat app working; a Stripe cancellation ends access within an hour after the paid period. `/subscribe` shows the Pay button and an emailed one-time sign-in link for subscribers in another browser (Google Identity Platform); `/setup` has Manage or cancel (Stripe portal) and Sign out; each Connect needs the subscriber's Allow click. Stateless DCR, body caps and rate limits, JSON logs, CI (`.github/workflows/ci.yml`), image built from `uv.lock` as non-root. Public site: `https://wisdomspringtech.github.io/` |
| Pull requests | Only when the user explicitly asks |

v1 scope remains: one authenticated Google identity, read-only agentic
retrieval over Google Drive, no application-owned RAG pipeline. 004 is a
MINOR paywall on that identity, not per-subscriber Google accounts.

`/speckit-analyze` is **not** the next step: it is a pre-implement artifact
check. After implement, `/speckit-converge` is the spec-vs-code gate.
Re-run analyze only if spec/plan/tasks are rewritten. Re-run converge only
after a later implement pass or a spec/plan/tasks rewrite.

## Accepted risks and open operator items (2026-10-01)

- **Accepted by the owner:** the server reads Drive with the owner's own gcloud
  login (`GOOGLE_AUTHORIZED_USER_JSON`), which also carries full Drive and
  Cloud scopes; Google refuses to narrow it. A dedicated service account was
  offered and declined. Keep that secret and project access tightly held.
- **Operator, not code:** save the Stripe customer portal settings in live mode
  (cancel at period end); terms, privacy, refund and contact pages on the
  business site; sales tax / where to sell; Stripe billing emails and failed
  payment settings; a content-rights review of `kb`; uploading `kb` changes with `scripts/sync-kb-to-drive.py` (005 T025, first run T026); a Cloud Billing budget,
  an uptime check and alert email.
- **Known limits of content protection** (007): a subscriber can collect a whole document passage by passage and keep it; the instruction not to show results is a request to the model.
- **Known limits:** revocation is per instance and `/mcp` checks the JWT only
  (access ends within one access-token lifetime); the webhook only logs.
