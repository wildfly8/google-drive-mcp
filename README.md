# Google Drive Agentic Retrieval MCP

Read-only agentic retrieval over Google Drive and Google Docs/Sheets/Slides,
served by a stateless MCP on Cloud Run, for any MCP-compatible reasoning agent.

This repository is developed with [Spec-Kit](https://github.com/github/spec-kit)
spec-driven development. Governing principles live in
[`.specify/memory/constitution.md`](.specify/memory/constitution.md) and bind
every subsequent spec, plan, task list, and implementation.

## Constitution (v4.0.0)

Google Drive is the sole source of truth. The MCP is a secure, deterministic,
ephemeral evidence-acquisition layer. The calling agent owns reasoning and the
retrieval loop. v1 is read-only, single Google identity per deployment, and
does not require an application-owned RAG index. A subscription buys the use of
the knowledge base through an AI app: no call returns a whole document.

See the constitution for the full invariant set (Articles I–XVI).

## How much text a subscriber can receive

`drive_grep` returns excerpts of up to 600 characters and `drive_read` one passage of up to 1,200. Both ask one function (`domain/release.py`) before any document text leaves the server:

| Limit | Value | Comes back |
| --- | --- | --- |
| New text from one file in one call | 5% of the file, at least 1,200 characters | next call |
| New text from all files | 5,000,000 characters | each calendar month (UTC) |
| Tool calls | 120 a minute, 600 an hour, per instance | with time |

Text already received is free to receive again. The server remembers what each subscriber received as one bit per 100 characters, in a private Cloud Storage bucket, under a keyed hash of the Stripe customer id: no document text, no search patterns, no names. If that record cannot be updated, no text is sent. Withheld text is always reported (`PARTIAL`, `withheld`, `notice`).

There is no lifetime limit on a file, so a subscriber who asks for passage after passage can receive all of it. The server instructions and the two tools that return text tell the model not to show results in full; that is a request, not a lock. The terms forbid copying the library. The reasoning and the known limits are in [007](specs/007-content-protection/spec.md).

## Connecting an AI chat app

This is standard **MCP Streamable HTTP** (`POST /mcp`). The host model — not this server — parses the user question and chooses `drive_ls` / `drive_find` / `drive_read` / `drive_grep` arguments. `tools/list` advertises when to use each tool and positive/negative examples.

**Auth:** [MCP OAuth 2.1](https://modelcontextprotocol.io/specification/2025-03-26/basic/authorization) on this origin (authorization code + PKCE, dynamic client registration, protected-resource metadata). Hosts send `Authorization: Bearer <access_token>` on `POST /mcp`. **USD 20 / month** via [Stripe Checkout](https://onto-kb-kxjtmypvfa-uc.a.run.app/subscribe) is required before the first Connect. After that, any AI chat app that finished Connect keeps calling tools while Stripe reports the subscription active. To use the subscription in another browser, ask `/subscribe` for a one-time sign-in link at the Stripe receipt email (sent by Google; an email address alone never grants access). Each Connect shows an **Allow** page with the app's return address; the code is issued only after the subscriber clicks Allow in the paying browser. Cancel any time with **Manage or cancel subscription** on the setup page (Stripe's customer portal): access continues to the end of the paid period, and the AI chat app loses it within an hour after that. **Sign out of this browser** forgets the subscription on a shared computer. `MCP_AUTH_TOKEN` is still not an API key.

### Add this connector in an AI chat app

Read-only Google Drive tools. This server cannot write, delete, or share. The app may still ask you to allow read-only tools and to enable the connector in a chat. Menu names differ by app.

**Connector URL:** shown on the setup page once your subscription is active. Paid setup steps for any AI chat app are on [https://onto-kb-kxjtmypvfa-uc.a.run.app/setup](https://onto-kb-kxjtmypvfa-uc.a.run.app/setup) after payment. Subscribe: [https://onto-kb-kxjtmypvfa-uc.a.run.app/subscribe](https://onto-kb-kxjtmypvfa-uc.a.run.app/subscribe) ($20 USD/month on Stripe; this origin never shows the operator’s bank or collects card numbers).

The only folder this server may read is `kb` and its descendants. Nothing outside `kb` is listed or read, not even names or ids. Omit `folder_id` on `drive_ls`, `drive_find`, and `drive_grep` to use `kb`. A `folder_id` or `file_id` outside `kb`, or one that does not exist, is `AUTHORIZATION_ERROR`. `drive_find` checks every filename under the folder, so a stem inside a word matches too, and unrelated files do not fill the result cap. One `drive_grep` searches at most 20 MB. A folder's own files come first: `drive_ls` lists files by name, then folders, `drive_find` returns shallower files first, and a folder grep scans shallower files first, smaller first within a level, so the examined essays in `kb`'s root are reached before the archives in its subfolders; a file that does not fit is listed in `deferred_file_ids` (grep that id on its own). When the result includes `next_cursor`, call `drive_grep` again with that value in the `next_cursor` argument, the same pattern, `case_sensitive`, `regex` and scope; after a `max_matches` stop it can continue inside a file (`file_id:N`), also for `file_ids` calls. A folder grep downloads small files in parallel, so one call usually covers every small file in `kb`. A single `file_id`, including a large year export, is still searched in one call. `pattern` is at most 512 characters; with `regex=true` a pattern that is too slow stops with `PARTIAL` (`max_execution_time`) and a cursor, so simplify it.

For operators: `DRIVE_ALLOWED_FOLDER_ID` is required. The server refuses to start when it is unset, blank, or an alias such as `root`. `scripts/deploy-cloud-run.sh` pins it to the `kb` folder id kept in the Secret Manager secret `DRIVE_ALLOWED_FOLDER_ID` (not in this repo), sends all traffic to the new revision, and deletes older Cloud Run revisions that lack it, since a rollback to one of those would serve the whole Drive.

Operator checklist for a paid deploy (details in `specs/004-paid-subscription/quickstart.md`):

- Secret Manager: `MCP_AUTH_TOKEN` (at least 32 random characters, or set `MCP_OAUTH_SIGNING_KEY`; the server refuses to start otherwise), `DRIVE_ALLOWED_FOLDER_ID`, `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID`, `STRIPE_WEBHOOK_SECRET`, the Google credential, and optionally `IDENTITY_TOOLKIT_API_KEY` for emailed sign-in links.
- Stripe Dashboard: save the **Customer portal** settings in live mode with cancellation at the end of the billing period, and turn on the portal link in customer emails. Until then **Manage or cancel subscription** answers 503.
- Stripe Dashboard: set the **Terms of service URL** (and the Privacy policy URL) under Settings → Business → Public details. Checkout requires a ticked Terms box (FR-019); without that URL Stripe refuses every session and **Pay** answers 503 (the 400 shows in Developers → Logs). A Stripe Sandbox keeps its own settings, so set it there too before testing.
- The deploy script refuses a working tree with uncommitted changes (`ALLOW_DIRTY=1` overrides) and runs the tests first (`SKIP_TESTS=1` skips). It deploys with 1 GiB, concurrency `CLOUD_RUN_CONCURRENCY` (default 10) and at most `CLOUD_RUN_MAX_INSTANCES` (default 3) instances, which is the cost ceiling; add a Cloud Billing budget alert as well.
- CI (`.github/workflows/ci.yml`) runs the tests, `ruff --select F,E9` and `pip-audit` on every push, and builds and checks the production image; the image is built from `uv.lock` and runs as a non-root user.
- Release ledger: the server creates the private bucket `<project>-onto-kb-ledger` on its first start and refuses to start if it cannot use it, so the previous revision keeps serving. What to do then: `specs/007-content-protection/quickstart.md`. Replacing the signing key (`MCP_OAUTH_SIGNING_KEY`, or `MCP_AUTH_TOKEN` when that is unset) starts every subscriber's record again.
- Automatic deploys: after the `test` and `image` jobs pass on `main`, the CI `deploy` job runs `scripts/deploy-cloud-run.sh` with `ONE_TIME_SETUP=0` (no API enabling, IAM grants or dashboards). It signs in to Google Cloud through Workload Identity Federation as `onto-kb-deployer`, with no stored key, and only for this repository's `main` branch in the GitHub environment `production`. It is skipped until a project owner runs `scripts/setup-github-deploy.sh` once (Cloud Shell) and adds the `production` environment, the four Actions secrets and the `GCP_REGION` variable it prints. The environment has no required reviewer by the owner's choice, so a push to `main` that passes CI goes live; add one there to make each deploy wait for a click ([005](specs/005-delivery-pipeline/spec.md) FR-005).
- Publishing `kb` content: `scripts/sync-kb-to-drive.py` mirrors the onto-kb repo into the Drive `kb` folder with your own Google sign-in. It shows a plan and changes nothing unless you add `--apply`, updates a changed file in place (so its Drive id is kept), never deletes (`--trash` moves a Drive-only file to the Drive trash), and refuses any folder that is not named `kb`. Run `uv run python scripts/sync-kb-to-drive.py --source ../onto-kb --folder-id <kb folder id>` and read the plan. The preview first prints the Google account it is signed in as, the folder's address and what the folder holds, so check that this is the folder the server reads (the id is in the `DRIVE_ALLOWED_FOLDER_ID` secret) and not another folder or account; if it wants to update almost every file, your checkout changed line endings (set `core.autocrlf false` and check out again). It is an operator tool outside `src/` and the image: the server still has no code path that writes to Drive (FR-023).

Public business site for Stripe verification (free GitHub Pages): [https://wisdomspringtech.github.io/](https://wisdomspringtech.github.io/). That page has one subscribe link and does not publish the connector URL.

1. In your AI chat app, add a remote MCP connector.
2. Name: **onto-kb**. Paste the connector URL from the setup page. Transport, if asked: Streamable HTTP.
3. Authentication: **Sign in** or **OAuth**. Leave extra request headers empty. Do not paste a static token.
4. Connect. Check the app address on the **Allow** page and click Allow; your browser returns to the app. There is no deployment password.
5. If the app asks you to **Always allow** read-only tools, allow them, then enable onto-kb in a chat.

Knowing the connector URL is not enough: Connect finishes only in a browser with an active subscription, after its Allow click. Drive calls require the short-lived token that app stores after Connect. Do not put `MCP_AUTH_TOKEN` in request headers.

Answers that use onto-kb cite it in one line only, `Source: onto-kb connector`, with no separate references, except that text quoted word for word from Stack Exchange keeps the link to its post beside the quote (it is CC BY-SA 4.0); the server's instructions and tool descriptions tell the AI app so. Tool results identify files by `file_id` and `file_name` only, with no link and no `source_url`, so an AI app has no source link to list or to offer as a download; the one cited line is the only source it should name. Document text is returned as evidence, in excerpts and passages; use `drive_read` with a match's `position` for the passage around it.

Any AI chat app that can add a remote MCP server uses that same URL and OAuth. Do not put tokens in the MCP URL or in tool arguments. Do not send `MCP_AUTH_TOKEN` as the `/mcp` Bearer.

Non-PII usage totals (Connect completions and first Drive tool use — not unique people): [https://onto-kb-kxjtmypvfa-uc.a.run.app/stats](https://onto-kb-kxjtmypvfa-uc.a.run.app/stats).

Business site visits (page, linking site, automated or not; nothing about the visitor) are log lines only the operator can read: Logs Explorer with `jsonPayload.event="site_visit"`.

Operators, in the deployment's Google Cloud project: Logs Explorer with `jsonPayload.event="oauth_connect"` on the Cloud Run service, Metrics Explorer (`logging.googleapis.com/user/onto_kb_oauth_connects` and `onto_kb_drive_first_uses`), and the Monitoring dashboard **onto-kb connect counter**. `scripts/ensure-connect-telemetry-gcp.sh` prints direct links for your project. Cloud Run’s own Metrics tab is only request/latency/error.

## Spec-Driven Development

Cursor skills are installed under `.cursor/skills/`. Use them in this order:

0. `/speckit-constitution` — project principles (done: v1.0.0; amended to v2.0.0 and v2.1.0 on 2026-10-04, v3.0.0 and v4.0.0 on 2026-12-25)
1. `/speckit-specify` — what to build (done: access control + retrieval core + connect counter)
2. `/speckit-clarify` — optional; de-risk underspecified areas (done: session 2026-09-08)
3. `/speckit-plan` — how to build it (done: access control + retrieval core + connect counter)
4. `/speckit-tasks` — actionable implementation tasks (done: access control, retrieval core, connect counter)
5. `/speckit-analyze` — optional; cross-artifact consistency (done: 2026-09-08; remediations and plan sync applied)
6. `/speckit-implement` — execute the tasks
7. `/speckit-converge` — compare the codebase to spec/plan/tasks and append remaining work

Feature specs (ready for implementation):

- [Access Control Boundary](specs/001-access-control/spec.md) — who may act, and on what authority
- [Retrieval Core](specs/002-retrieval-core/spec.md) — discover, read, exact-search once a call is cleared
- [Non-PII Connect Counter](specs/003-connect-counter/spec.md) — Connect and first Drive-use counts on `/stats` and the GCP dashboard **onto-kb connect counter**
- [Mandatory paid subscription](specs/004-paid-subscription/spec.md) — $20 USD/month Stripe Checkout before MCP Connect; Checkout requires a ticked box that accepts the Terms and asks for access to start at once (a withdrawal right, where the buyer's law gives one, stays, pro rata)
- [Delivery pipeline](specs/005-delivery-pipeline/spec.md) — CI tests and an image build on every push; `main` deploys to Cloud Run once they pass, without a stored key
- [Required kills](specs/006-required-kills/spec.md) — per invariant, the wrong changes the test suite must fail on, and the test that fails on each (a draft the owner has not reviewed yet); the runner is in `scripts/required_kills/`
- [Content protection](specs/007-content-protection/spec.md) — excerpts and passages instead of files, a monthly allowance per subscriber, and the ledger that remembers it

Repeat implement and converge until converge reports **Converged**.

The Specify CLI (`specify-cli` 1.0.4) initialized this project with the
`cursor-agent` integration and bash scripts. Refresh managed files with
`specify integration upgrade` after upgrading the CLI.

Shared pickup state for the next Cloud Agent:

- `.specify/memory/project-status.md` — current SDD phase
- `.cursor/rules/spec-kit-sdd.mdc` — always-on constitution and next-step rules
- `.cursor/environment.json` — installs `uv` and `specify-cli` on Cloud Agent boot

## Out of v1 scope

Multi-tenant access, write capability, persistent caches, and
semantic/vector retrieval are MAJOR constitutional changes (Article XIV)
and MUST be specified before any implementation work.
