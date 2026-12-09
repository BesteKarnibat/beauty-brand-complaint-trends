#!/usr/bin/env bash
# Delete the live-feed subscription and topic, then confirm nothing is left.
set -euo pipefail
source "$(dirname "$0")/config.sh"
gcloud pubsub subscriptions delete "$SUBSCRIPTION" --project="$PROJECT" --quiet || true
gcloud pubsub topics delete "$TOPIC" --project="$PROJECT" --quiet || true
echo "topics left:";        gcloud pubsub topics list --project="$PROJECT" --format="value(name)"
echo "subscriptions left:"; gcloud pubsub subscriptions list --project="$PROJECT" --format="value(name)"
