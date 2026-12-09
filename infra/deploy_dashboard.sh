#!/usr/bin/env bash
# Build and deploy the dashboard to Cloud Run (public URL). Re-run to redeploy.
# Needs the secret mongodb-uri-ro (a read-only Atlas user; see infra/dashboard_secret.sh).
# Cost: scales to zero (min-instances 0), so ~$0 when idle; builds use the Cloud Build free tier.
set -euo pipefail
source "$(dirname "$0")/config.sh"
cd "$(dirname "$0")/.."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com --project="$PROJECT"
gcloud run deploy beauty-complaint-radar --source . --region="$REGION" --project="$PROJECT" \
  --allow-unauthenticated --service-account="$COMPUTE_SA" \
  --set-secrets=MONGODB_URI_RO=mongodb-uri-ro:latest \
  --memory=2Gi --cpu=1 --min-instances=0 --max-instances=2 --timeout=3600 --session-affinity
gcloud run services describe beauty-complaint-radar --region="$REGION" --project="$PROJECT" --format="value(status.url)"
