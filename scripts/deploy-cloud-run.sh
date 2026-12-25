#!/usr/bin/env bash
# Build this repo on Cloud Build and deploy Streamable HTTP MCP to Cloud Run.
# Does not print secret values.
set -euo pipefail

PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
if [[ -z "$PROJECT" ]]; then
  echo "Set GCP_PROJECT or run: gcloud config set project <project-id>" >&2
  exit 1
fi
REGION="${GCP_REGION:-us-central1}"
SERVICE="${CLOUD_RUN_SERVICE:-onto-kb}"
AR_REPO="${ARTIFACT_REPO:-cloud-run-source-deploy}"
# ONE_TIME_SETUP=0 (the GitHub deploy job) skips enabling APIs, granting IAM and the
# telemetry dashboard: those need far broader rights than a deploy, and an
# operator runs them once (this script with the default 1, or
# scripts/setup-github-deploy.sh).
ONE_TIME_SETUP="${ONE_TIME_SETUP:-1}"

# Preflight: --source uploads the working tree, so deploy only committed, tested code.
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ "${ALLOW_DIRTY:-0}" != "1" ]]; then
  if ! GIT_DIRTY="$(git -C "$REPO_ROOT" status --porcelain)"; then
    echo "Cannot read git status of ${REPO_ROOT}. Set ALLOW_DIRTY=1 to deploy anyway." >&2
    exit 1
  fi
  if [[ -n "$GIT_DIRTY" ]]; then
    echo "Uncommitted changes in ${REPO_ROOT}. Commit them, or set ALLOW_DIRTY=1." >&2
    exit 1
  fi
fi
if [[ "${SKIP_TESTS:-0}" != "1" ]] && command -v uv >/dev/null 2>&1; then
  echo "Running tests before deploy (SKIP_TESTS=1 skips)..."
  # --locked: a stale uv.lock fails here instead of being rewritten (the image uses the lock).
  if ! (cd "$REPO_ROOT" && uv run --locked pytest -q --ignore=tests/e2e); then
    echo "Tests failed. Not deploying." >&2
    exit 1
  fi
fi

need_gcloud() {
  if ! command -v gcloud >/dev/null 2>&1; then
    echo "gcloud is not on PATH. Install the Google Cloud SDK and authenticate." >&2
    exit 1
  fi
  if ! gcloud auth print-access-token >/dev/null 2>&1; then
    echo "No GCP credentials in this environment." >&2
    echo "Authenticate a deploy identity (not an OAuth refresh token) then retry." >&2
    exit 1
  fi
}

secret_exists() {
  gcloud secrets describe "$1" --project="$PROJECT" >/dev/null 2>&1
}

need_gcloud
gcloud config set project "$PROJECT" >/dev/null

if [[ "$ONE_TIME_SETUP" == "1" ]]; then
  echo "Enabling APIs on ${PROJECT}..."
  gcloud services enable \
    run.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    secretmanager.googleapis.com \
    drive.googleapis.com \
    logging.googleapis.com \
    monitoring.googleapis.com \
    --project="$PROJECT"
fi

if ! secret_exists MCP_AUTH_TOKEN; then
  echo "Missing Secret Manager secret: MCP_AUTH_TOKEN" >&2
  exit 1
fi
if secret_exists GOOGLE_AUTHORIZED_USER_JSON; then
  :
elif secret_exists GOOGLE_REFRESH_TOKEN && secret_exists GOOGLE_CLIENT_ID && secret_exists GOOGLE_CLIENT_SECRET; then
  :
else
  echo "Need GOOGLE_AUTHORIZED_USER_JSON, or GOOGLE_REFRESH_TOKEN plus OAuth client secrets." >&2
  exit 1
fi

if ! secret_exists MCP_PRINCIPAL_ID; then
  if [[ "$ONE_TIME_SETUP" != "1" ]]; then
    echo "Missing Secret Manager secret MCP_PRINCIPAL_ID. Run one deploy with ONE_TIME_SETUP=1." >&2
    exit 1
  fi
  printf '%s' "${MCP_PRINCIPAL_ID:-throwaway-drive}" | gcloud secrets create MCP_PRINCIPAL_ID \
    --project="$PROJECT" --data-file=-
fi

SECRET_BIND="MCP_AUTH_TOKEN=MCP_AUTH_TOKEN:latest,MCP_PRINCIPAL_ID=MCP_PRINCIPAL_ID:latest"
GRANT_SECRETS=(MCP_AUTH_TOKEN MCP_PRINCIPAL_ID)
if secret_exists GOOGLE_AUTHORIZED_USER_JSON; then
  SECRET_BIND="${SECRET_BIND},GOOGLE_AUTHORIZED_USER_JSON=GOOGLE_AUTHORIZED_USER_JSON:latest"
  GRANT_SECRETS+=(GOOGLE_AUTHORIZED_USER_JSON)
fi
if secret_exists GOOGLE_CLIENT_ID; then
  SECRET_BIND="${SECRET_BIND},GOOGLE_CLIENT_ID=GOOGLE_CLIENT_ID:latest"
  GRANT_SECRETS+=(GOOGLE_CLIENT_ID)
fi
if secret_exists GOOGLE_CLIENT_SECRET; then
  SECRET_BIND="${SECRET_BIND},GOOGLE_CLIENT_SECRET=GOOGLE_CLIENT_SECRET:latest"
  GRANT_SECRETS+=(GOOGLE_CLIENT_SECRET)
fi
if secret_exists GOOGLE_REFRESH_TOKEN; then
  SECRET_BIND="${SECRET_BIND},GOOGLE_REFRESH_TOKEN=GOOGLE_REFRESH_TOKEN:latest"
  GRANT_SECRETS+=(GOOGLE_REFRESH_TOKEN)
fi
if secret_exists STRIPE_SECRET_KEY; then
  SECRET_BIND="${SECRET_BIND},STRIPE_SECRET_KEY=STRIPE_SECRET_KEY:latest"
  GRANT_SECRETS+=(STRIPE_SECRET_KEY)
fi
if secret_exists STRIPE_WEBHOOK_SECRET; then
  SECRET_BIND="${SECRET_BIND},STRIPE_WEBHOOK_SECRET=STRIPE_WEBHOOK_SECRET:latest"
  GRANT_SECRETS+=(STRIPE_WEBHOOK_SECRET)
fi
if secret_exists STRIPE_PRICE_ID; then
  SECRET_BIND="${SECRET_BIND},STRIPE_PRICE_ID=STRIPE_PRICE_ID:latest"
  GRANT_SECRETS+=(STRIPE_PRICE_ID)
fi
# Google Identity Platform key for emailed sign-in links that continue a
# subscription in another browser. Without it, /subscribe offers no email option.
if secret_exists IDENTITY_TOOLKIT_API_KEY; then
  SECRET_BIND="${SECRET_BIND},IDENTITY_TOOLKIT_API_KEY=IDENTITY_TOOLKIT_API_KEY:latest"
  GRANT_SECRETS+=(IDENTITY_TOOLKIT_API_KEY)
fi

if [[ "$ONE_TIME_SETUP" == "1" ]]; then
  PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
  RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
  CLOUDBUILD_SA="${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"

  echo "Granting runtime SA Secret Manager access..."
  for name in "${GRANT_SECRETS[@]}"; do
    gcloud secrets add-iam-policy-binding "$name" \
      --project="$PROJECT" \
      --member="serviceAccount:${RUNTIME_SA}" \
      --role="roles/secretmanager.secretAccessor" \
      --quiet >/dev/null
  done

  gcloud projects add-iam-policy-binding "$PROJECT" \
    --member="serviceAccount:${CLOUDBUILD_SA}" \
    --role="roles/run.admin" \
    --quiet >/dev/null || true

  # The runtime account; builds.builder also lets the server keep its release ledger bucket.
  echo "Granting Cloud Build compute SA storage and Artifact Registry access..."
  for role in \
    roles/storage.objectViewer \
    roles/artifactregistry.writer \
    roles/logging.logWriter \
    roles/logging.viewer \
    roles/cloudbuild.builds.builder; do
    gcloud projects add-iam-policy-binding "$PROJECT" \
      --member="serviceAccount:${RUNTIME_SA}" \
      --role="$role" \
      --quiet >/dev/null || true
  done
fi

# A 20 MB file holds several copies of its text while it is decoded and
# searched (around 100 MB), and two such downloads may run at once per
# instance, so 1 GiB leaves room for the other concurrent requests. Concurrency
# and max instances set a cost ceiling: at most 3 x 10 requests in flight unless
# overridden. --timeout stays 60 s; Drive HTTP calls give up after 20 s.
DEPLOY_ARGS=(
  run deploy "$SERVICE"
  --project="$PROJECT"
  --region="$REGION"
  --source="$(cd "$(dirname "$0")/.." && pwd)"
  --allow-unauthenticated
  --set-secrets="${SECRET_BIND}"
  --memory=1Gi
  --concurrency="${CLOUD_RUN_CONCURRENCY:-10}"
  --max-instances="${CLOUD_RUN_MAX_INSTANCES:-3}"
  --timeout=60
  --quiet
)
# Prefer an already-deployed origin so OAuth issuer == the URL hosts paste.
EXISTING_URL="$(gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)' 2>/dev/null || true)"
# On a first deploy there is no URL yet; it is aligned right after deploy.
DEFAULT_PUBLIC_URL="${EXISTING_URL:-}"
CANONICAL_PUBLIC="${MCP_PUBLIC_URL:-${DEFAULT_PUBLIC_URL}}"
CANONICAL_PUBLIC="${CANONICAL_PUBLIC%/}"
DEPLOY_ENV="MCP_PUBLIC_URL=${CANONICAL_PUBLIC}"
# The only readable folder is kb and its descendants. --set-env-vars replaces
# the env set, so this bind is the live allow-list (omitted ls/find/grep use kb;
# a named folder_id or file_id outside kb is AUTHORIZATION_ERROR). The id is
# pinned in Secret Manager (secret DRIVE_ALLOWED_FOLDER_ID), not in this public
# repo and not read from the operator's shell, so a stray DRIVE_ALLOWED_FOLDER_ID
# cannot widen it. The server refuses to start without it.
if ! secret_exists DRIVE_ALLOWED_FOLDER_ID; then
  echo "Missing Secret Manager secret DRIVE_ALLOWED_FOLDER_ID (the kb folder id)." >&2
  exit 1
fi
KB_FOLDER_ID="$(gcloud secrets versions access latest --secret=DRIVE_ALLOWED_FOLDER_ID --project="$PROJECT")"
if [[ ! "$KB_FOLDER_ID" =~ ^[A-Za-z0-9_-]{10,128}$ ]]; then
  echo "Secret DRIVE_ALLOWED_FOLDER_ID is not a Drive folder id. Stopping." >&2
  exit 1
fi
DEPLOY_ENV="${DEPLOY_ENV},DRIVE_ALLOWED_FOLDER_ID=${KB_FOLDER_ID}"
DEPLOY_ENV="${DEPLOY_ENV},MCP_OAUTH_AUTO_APPROVE=true"
DEPLOY_ENV="${DEPLOY_ENV},GOOGLE_CLOUD_PROJECT=${PROJECT}"
DEPLOY_ENV="${DEPLOY_ENV},MCP_STATS_FROM_LOGS=true"
# Private bucket that remembers how much of each file a subscriber has received, so kb
# cannot be copied a piece at a time. The server creates it on its first start (the runtime
# account's cloudbuild.builds.builder role, granted above by the one-time setup, allows it)
# and refuses to start if it cannot use it; the running revision then keeps serving.
DEPLOY_ENV="${DEPLOY_ENV},RELEASE_LEDGER_BUCKET=${PROJECT}-onto-kb-ledger"
DEPLOY_ENV="${DEPLOY_ENV},RELEASE_LEDGER_LOCATION=${REGION}"
# The paywall is mandatory. Without the Stripe key and price the server would
# serve kb to anyone, so refuse to deploy instead of failing open.
if secret_exists STRIPE_SECRET_KEY && secret_exists STRIPE_PRICE_ID; then
  DEPLOY_ENV="${DEPLOY_ENV},MCP_SUBSCRIPTION_REQUIRED=true"
else
  echo "STRIPE_SECRET_KEY and STRIPE_PRICE_ID must be in Secret Manager. Refusing to deploy without the paywall." >&2
  exit 1
fi
DEPLOY_ARGS+=(--set-env-vars="${DEPLOY_ENV}")

echo "Deploying ${SERVICE} to Cloud Run (${REGION})..."
gcloud "${DEPLOY_ARGS[@]}"

URL="$(gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)')"
URL="${URL%/}"
if [[ "$CANONICAL_PUBLIC" != "$URL" ]]; then
  echo "Aligning MCP_PUBLIC_URL to ${URL}..."
  gcloud run services update "$SERVICE" \
    --project="$PROJECT" \
    --region="$REGION" \
    --update-env-vars="MCP_PUBLIC_URL=${URL}" \
    --quiet
fi

# kb-only guard. A pinned, tagged or rolled-back revision keeps its own code
# and env, so check the newest revision carries the kb allow-list (it already
# serves; the server refuses to start without one), send all traffic to it, drop traffic tags, and delete every
# other revision. Roll back by redeploying an older commit instead.
revision_folder() {
  gcloud run revisions describe "$1" --project="$PROJECT" --region="$REGION" --format=json \
    | python3 -c 'import json, sys
env = json.load(sys.stdin)["spec"]["containers"][0].get("env") or []
print(next((e.get("value", "") for e in env if e.get("name") == "DRIVE_ALLOWED_FOLDER_ID"), ""))'
}
LATEST="$(gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.latestReadyRevisionName)')"
if [[ -z "$LATEST" || "$(revision_folder "$LATEST")" != "$KB_FOLDER_ID" ]]; then
  echo "Revision ${LATEST:-<none>} does not carry the pinned DRIVE_ALLOWED_FOLDER_ID. Stopping." >&2
  exit 1
fi
echo "Routing all traffic to ${LATEST} and clearing traffic tags..."
# --to-latest, not a pinned revision name: pinned traffic keeps the next
# deploy's new revision at 0%, while latest follows each new deploy.
gcloud run services update-traffic "$SERVICE" \
  --project="$PROJECT" \
  --region="$REGION" \
  --to-latest \
  --clear-tags \
  --quiet >/dev/null
echo "Deleting every older revision..."
# A plain assignment so set -e stops the script if the listing fails.
REVISIONS="$(gcloud run revisions list --service="$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(metadata.name)')"
if ! grep -qxF "$LATEST" <<<"$REVISIONS"; then
  echo "Revision list does not include ${LATEST}; cannot confirm old revisions are gone." >&2
  exit 1
fi
NOT_DELETED=()
for rev in $REVISIONS; do
  [[ "$rev" == "$LATEST" ]] && continue
  echo "  deleting ${rev}"
  gcloud run revisions delete "$rev" --project="$PROJECT" --region="$REGION" --quiet \
    || NOT_DELETED+=("$rev")
done
if (( ${#NOT_DELETED[@]} )); then
  echo "Could not delete revisions: ${NOT_DELETED[*]}" >&2
  echo "Only ${LATEST} should exist. Remove their traffic, then delete them by hand." >&2
  exit 1
fi
echo "LIVE_MCP_URL=${URL}/mcp"
if [[ "$ONE_TIME_SETUP" == "1" ]]; then
  echo "Ensuring connect-counter log metrics and Monitoring dashboard..."
  GOOGLE_CLOUD_PROJECT="$PROJECT" GCP_PROJECT="$PROJECT" \
    bash "$(cd "$(dirname "$0")" && pwd)/ensure-connect-telemetry-gcp.sh"
fi
echo "Deploy complete. Hosts use MCP OAuth 2.1 against this origin."
echo "Set LIVE_MCP_URL and MCP_AUTH_TOKEN (consent password from Secret Manager, not chat) for live E2E."
