# Quickstart: Content Protection

## Check it locally

```bash
uv run pytest -q tests/unit/test_release.py tests/unit/test_release_ledger.py tests/contract/test_not_downloadable.py
uv run python scripts/required_kills/run.py --run --groups G15
```

## Operate it

- **First deploy.** Nothing to do. The deploy script sets `RELEASE_LEDGER_BUCKET=<project-id>-onto-kb-ledger`, and the server creates that bucket on its first start.
- **The new revision does not start** and its log says `The release ledger cannot be used (create http_403)`: the runtime account may not create buckets. The old revision keeps serving. In Cloud Shell, as a project owner, create the bucket and grant access to it, then deploy again:

  ```bash
  gcloud storage buckets create gs://<project-id>-onto-kb-ledger --location=<region> \
    --uniform-bucket-level-access --public-access-prevention
  gcloud storage buckets add-iam-policy-binding gs://<project-id>-onto-kb-ledger \
    --member="serviceAccount:<project-number>-compute@developer.gserviceaccount.com" \
    --role=roles/storage.objectUser
  ```

  A bucket made by hand has no deletion rule: add one that deletes objects older than 400 days (`gcloud storage buckets update --lifecycle-file`), because the privacy page promises it.

  The server must also be able to list the project's buckets (`storage.buckets.list`).
- **Failures while running** are logged as `release_ledger_failed`. Subscribers see `TEMPORARY_STORAGE_ERROR` and no text.
- **Delete one subscriber's record** (a deletion request, or to give them a new share). The object's name is a keyed hash of the Stripe customer id. In Cloud Shell, with the repository checked out:

  ```bash
  export MCP_AUTH_TOKEN="$(gcloud secrets versions access latest --secret=MCP_AUTH_TOKEN)"
  NAME="$(uv run python -c 'import sys
  from google_drive_mcp.infra.config import Settings
  from google_drive_mcp.infra.mcp_auth.tokens import release_key
  print(release_key(Settings.from_env(), sys.argv[1]))' cus_XXXX)"
  gcloud storage rm "gs://<project-id>-onto-kb-ledger/$NAME"
  ```

  If `MCP_OAUTH_SIGNING_KEY` is set on the service, export that too. Replacing the signing key starts every record again.
- **Change a number.** Edit the constant, the table in [plan.md](./plan.md), `tests/contract/test_published_limits.py` and the text in `mcp/tool_schema.py`. If the 40% changes, also `/subscribe` and the public site.
