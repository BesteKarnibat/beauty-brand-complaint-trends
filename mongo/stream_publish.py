"""Live feed, part 1: replay the flagged brands' 2023 reviews into Pub/Sub, in time order.

Reads the 2023 reviews (7,584) of the 11 flagged brands from the export made by
spark/export_mongo.py (local/exports/mongo_reviews), sorts them by review time, and publishes
one message per review to the topic in infra/config.sh ($TOPIC), at --rate messages per second.
mongo/stream_subscribe.py reads them and updates Atlas as they arrive.

Each message is a small JSON object: review key, brand, rating, review time, title (no user id,
no review text). Attribute brand_key is set so a subscription could filter by brand.

Usage (repo root, after infra/pubsub_create.sh):
    .venv/bin/python mongo/stream_publish.py --rate 50        # ~2.5 min for all 7,584
    .venv/bin/python mongo/stream_publish.py --rate 50 --limit 200   # short test
"""
import argparse
import json
import time
from datetime import timezone

import duckdb
from google.cloud import pubsub_v1

from gcp_auth import gcloud_credentials

PROJECT, TOPIC = "adsp32030-finalproject", "reviews-live"

ap = argparse.ArgumentParser()
ap.add_argument("--rate", type=float, default=50, help="messages per second")
ap.add_argument("--limit", type=int, default=None)
a = ap.parse_args()

rows = duckdb.sql(f"""
    SELECT _id, brand_key, brand_name, rating, review_ts, title
    FROM read_json_auto('local/exports/mongo_reviews/part-*.json')
    WHERE year = 2023 ORDER BY review_ts, _id {f'LIMIT {a.limit}' if a.limit else ''}""").fetchall()

publisher = pubsub_v1.PublisherClient(credentials=gcloud_credentials())
topic = publisher.topic_path(PROJECT, TOPIC)
futures, t0 = [], time.time()
for i, (key, brand, name, rating, ts, title) in enumerate(rows, 1):
    msg = {"_id": key, "brand_key": brand, "brand_name": name, "rating": rating,
           "review_ts": ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "title": (title or "")[:200], "published_at": time.time()}
    futures.append(publisher.publish(topic, json.dumps(msg).encode("utf-8"), brand_key=brand))
    if i % 500 == 0 or i == len(rows):
        print(f"published {i:,}/{len(rows):,}  (feed time {msg['review_ts'][:10]})", flush=True)
    sleep = t0 + i / a.rate - time.time()
    if sleep > 0:
        time.sleep(sleep)

ids = [f.result(timeout=60) for f in futures]   # raises if any publish failed
print(f"\nPUBLISHED {len(ids):,} messages in {time.time() - t0:.0f} s; all acknowledged by Pub/Sub: "
      f"{'PASS' if len(ids) == len(rows) else 'FAIL'}")
