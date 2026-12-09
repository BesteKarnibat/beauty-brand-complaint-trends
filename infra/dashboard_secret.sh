#!/usr/bin/env bash
# Put the read-only Atlas URI (MONGODB_URI_RO in .env) into Secret Manager, without printing it,
# and let the Cloud Run service account read it. Re-run after changing the password.
set -euo pipefail
source "$(dirname "$0")/config.sh"
cd "$(dirname "$0")/.."
gcloud services enable secretmanager.googleapis.com --project="$PROJECT"
uri=$(grep '^MONGODB_URI_RO=' .env | head -1 | cut -d= -f2- | tr -d "\"'")
[ -n "$uri" ] || { echo "MONGODB_URI_RO missing from .env"; exit 1; }
if gcloud secrets describe mongodb-uri-ro --project="$PROJECT" >/dev/null 2>&1; then
  printf '%s' "$uri" | gcloud secrets versions add mongodb-uri-ro --data-file=- --project="$PROJECT"
else
  printf '%s' "$uri" | gcloud secrets create mongodb-uri-ro --data-file=- --replication-policy=automatic --project="$PROJECT"
fi
gcloud secrets add-iam-policy-binding mongodb-uri-ro --project="$PROJECT" \
  --member="serviceAccount:$COMPUTE_SA" --role=roles/secretmanager.secretAccessor >/dev/null
echo "secret mongodb-uri-ro ready"
