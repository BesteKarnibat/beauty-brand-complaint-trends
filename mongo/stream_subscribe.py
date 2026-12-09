"""Live feed, part 2: read the Pub/Sub messages and keep running stats in Atlas, live.

Every half second, for the messages received from $SUBSCRIPTION (infra/config.sh):
  1. bulk insert the reviews into beauty.live_reviews (_id = review key)
  2. for the ones that were new, one atomic counter update per brand in beauty.live_brand_stats
     (n, n_low, rate, last review time); a redelivered message hits the duplicate key in
     step 1 and is skipped, so a review is never counted twice
  3. acknowledge the messages (only after both writes succeed)
Batching matters: one write per message managed only ~25 messages/s from a laptop (two round
trips to Atlas each), so a 50/s replay fell ~50 s behind. Batches keep up with hundreds/s.
The dashboard reads beauty.live_brand_stats, which also holds each brand's 2022 low-star rate
(from beauty.reviews) so the live 2023 rate can be shown next to last year's.

Stops when --expect reviews are in Atlas (or after --idle seconds with no messages), then checks:
  - live_reviews = expected 7,584 (or --expect)
  - per-brand counters = a fresh aggregation over live_reviews (MQL)
    = DuckDB over the 2023 rows of the export file (SQL)

Usage (repo root), in a second terminal before or while the publisher runs:
    .venv/bin/python mongo/stream_subscribe.py --reset
"""
import argparse
import json
import threading
import time
from datetime import datetime, timezone

import duckdb
from google.cloud import pubsub_v1
from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError

from gcp_auth import gcloud_credentials

PROJECT, SUBSCRIPTION = "adsp32030-finalproject", "reviews-live-atlas"

ap = argparse.ArgumentParser()
ap.add_argument("--reset", action="store_true", help="drop the live collections first")
ap.add_argument("--idle", type=int, default=120, help="stop after this many seconds with no messages")
ap.add_argument("--expect", type=int, default=7584)
ap.add_argument("--check-only", action="store_true", help="skip listening, just run the checks")
a = ap.parse_args()

uri = next(l for l in open(".env") if l.startswith("MONGODB_URI=")).split("=", 1)[1].strip().strip("'\"")
db = MongoClient(uri)["beauty"]
live, stats = db["live_reviews"], db["live_brand_stats"]

if a.reset:
    live.drop(); stats.drop()
    # Baseline: each brand's 2022 low-star rate, for the dashboard to compare against
    for r in db["reviews"].aggregate([
            {"$match": {"year": 2022}},
            {"$group": {"_id": "$brand_key", "brand_name": {"$first": "$brand_name"}, "n22": {"$sum": 1},
                        "low22": {"$sum": {"$cond": [{"$lte": ["$rating", 2]}, 1, 0]}}}}]):
        stats.insert_one({"_id": r["_id"], "brand_name": r["brand_name"], "rate_2022": r["low22"] / r["n22"],
                          "n": 0, "n_low": 0, "rate": None, "last_review_ts": None})
    print(f"reset: live collections dropped; baseline 2022 rates for {stats.count_documents({})} brands")

lock, seen = threading.Lock(), {"n": 0, "dup": 0, "last": time.time(), "lag": []}
inbox = []   # messages handed over by the Pub/Sub callback threads, written in batches below


def handle(message):
    """Pub/Sub callback: just queue the message; the main loop writes and acks in batches."""
    with lock:
        inbox.append(message)


def flush():
    """Write one batch: bulk insert the new reviews, one counter update per brand, then ack.

    Redelivered messages hit the duplicate _id in insert_many(ordered=False) and are skipped,
    so a review is never counted twice. Messages are acked only after both writes succeed;
    if a write fails, they are not acked and Pub/Sub delivers them again.
    """
    with lock:
        batch, inbox[:] = inbox[:], []
    if not batch:
        return
    docs = {}
    for msg in batch:
        m = json.loads(msg.data)
        docs[m["_id"]] = {**m, "review_ts": datetime.strptime(m["review_ts"], "%Y-%m-%dT%H:%M:%SZ")
                          .replace(tzinfo=timezone.utc), "received_at": datetime.now(timezone.utc)}
    dup = set()
    try:
        live.insert_many(list(docs.values()), ordered=False)
    except BulkWriteError as e:
        bad = [w for w in e.details["writeErrors"] if w["code"] != 11000]
        if bad:
            raise
        keys = list(docs)                 # same order as the inserted list
        dup = {keys[w["index"]] for w in e.details["writeErrors"]}
    new = [d for k, d in docs.items() if k not in dup]
    per_brand = {}
    for d in new:
        b = per_brand.setdefault(d["brand_key"], {"n": 0, "low": 0, "last": d["review_ts"], "name": d["brand_name"]})
        b["n"] += 1; b["low"] += d["rating"] <= 2; b["last"] = max(b["last"], d["review_ts"])
    if per_brand:
        # Pipeline update per brand: counters and rate change together, in one atomic step
        stats.bulk_write([UpdateOne({"_id": k}, [
            {"$set": {"brand_name": {"$ifNull": ["$brand_name", v["name"]]},
                      "n": {"$add": [{"$ifNull": ["$n", 0]}, v["n"]]},
                      "n_low": {"$add": [{"$ifNull": ["$n_low", 0]}, v["low"]]},
                      "last_review_ts": {"$max": ["$last_review_ts", v["last"]]}}},
            {"$set": {"rate": {"$divide": ["$n_low", "$n"]}}}], upsert=True)
            for k, v in per_brand.items()], ordered=False)
    for msg in batch:
        msg.ack()
    now = time.time()
    before = seen["n"]
    seen["n"] += len(new); seen["dup"] += len(batch) - len(new); seen["last"] = now
    seen["lag"] += [now - d["published_at"] for d in new]
    if seen["n"] // 500 > before // 500:
        latest = max(d["review_ts"] for d in new) if new else None
        print(f"received {seen['n']:,}  (feed time {latest:%Y-%m-%d})" if latest else f"received {seen['n']:,}", flush=True)


if a.check_only:
    seen["last"] = 0
sub = pubsub_v1.SubscriberClient(credentials=gcloud_credentials())
path = sub.subscription_path(PROJECT, SUBSCRIPTION)
future = None if a.check_only else sub.subscribe(
    path, callback=handle, flow_control=pubsub_v1.types.FlowControl(max_messages=2000))
print("checks only" if a.check_only else
      f"listening on {path} (stops when {a.expect:,} are in Atlas, or after {a.idle} s idle) ...", flush=True)
try:
    while not a.check_only:
        time.sleep(0.5)
        flush()
        if live.estimated_document_count() >= a.expect and not inbox:
            break
        if time.time() - seen["last"] > a.idle and not inbox:
            break
finally:
    if future:
        future.cancel()
        try:
            future.result(timeout=30)
        except Exception:
            pass
        flush()   # anything handed over while shutting down
    sub.close()

# ---------------------------------------------------------------- checks
n_live = live.count_documents({})
mql = {r["_id"]: (r["n"], r["low"]) for r in live.aggregate([
    {"$group": {"_id": "$brand_key", "n": {"$sum": 1}, "low": {"$sum": {"$cond": [{"$lte": ["$rating", 2]}, 1, 0]}}}}])}
counters = {s["_id"]: (s["n"], s["n_low"]) for s in stats.find({"n": {"$gt": 0}})}
# The first --expect reviews in the publisher's order (all 7,584 for a full replay)
sql = {b: (n, low) for b, n, low in duckdb.sql(f"""
    WITH fed AS (SELECT brand_key, rating FROM read_json_auto('local/exports/mongo_reviews/part-*.json')
                 WHERE year = 2023 ORDER BY review_ts, _id LIMIT {a.expect})
    SELECT brand_key, COUNT(*), SUM(CASE WHEN rating <= 2 THEN 1 ELSE 0 END) FROM fed GROUP BY 1""").fetchall()}
lag = sorted(seen["lag"])

print(f"\nreceived {seen['n']:,} new messages, {seen['dup']} redelivered duplicates ignored")
if lag:
    print(f"publish -> Atlas lag: median {lag[len(lag) // 2]:.2f} s, 95th percentile {lag[int(len(lag) * .95)]:.2f} s")
print("live 2023 low-star rate vs 2022:")
for s in stats.find().sort("rate", -1):
    if s["rate"] is not None:
        print(f"  {s['brand_name'][:20]:20s} {100 * s['rate']:5.1f}%  (2022 {100 * s['rate_2022']:5.1f}%, n={s['n']:,})")
checks = [
    (f"live_reviews = expected {a.expect:,}", n_live == a.expect, n_live),
    ("counters = MQL aggregation over live_reviews", counters == mql, f"{len(counters)} brands"),
    (f"counters = DuckDB over the first {a.expect:,} 2023 reviews of the export", counters == sql,
     f"{len(sql)} brands"),
]
print("=== CHECKS ===")
for name, ok, detail in checks:
    print(f"  [{'PASS' if ok else 'SKIP' if ok is None else 'FAIL'}] {name}: {detail}")
