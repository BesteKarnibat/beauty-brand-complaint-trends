#!/usr/bin/env bash
# Create the live-feed topic and the subscription the Atlas subscriber reads.
# Pub/Sub at this volume (~7,600 small messages per replay) is inside the free tier.
# The subscription deletes itself after 1 day without use. Always run pubsub_delete.sh after.
set -euo pipefail
source "$(dirname "$0")/config.sh"
gcloud services enable pubsub.googleapis.com --project="$PROJECT"
gcloud pubsub topics create "$TOPIC" --project="$PROJECT"
gcloud pubsub subscriptions create "$SUBSCRIPTION" --topic="$TOPIC" --project="$PROJECT" \
  --ack-deadline=60 --message-retention-duration=1h --expiration-period=1d
gcloud pubsub topics list --project="$PROJECT" --format="value(name)"
gcloud pubsub subscriptions list --project="$PROJECT" --format="value(name)"
