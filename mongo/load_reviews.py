"""Load the flagged brands' reviews into MongoDB Atlas (beauty.reviews) and build the indexes.

Input:  gs://adsp32030-amazon-reviews/exports/mongo_reviews/  (written by spark/export_mongo.py)
Output: Atlas database `beauty`, collection `reviews`, one document per review (_id = review key
        user_id|parent_asin|timestamp), plus:
          - regular indexes on (brand_key, year) and (rating)
          - Atlas Search index `review_text` on title + text (English analyzer), with
            brand_key and year as filter fields (for query 05)
Checks: documents = lines in the export = 190,711, and the per-brand x year counts from an
        MQL aggregation equal the DuckDB mart (local/marts/brand_year_metrics).

Usage (repo root, after `infra/fetch_local.sh` has refreshed local/marts):
    .venv/bin/python mongo/load_reviews.py
Reads MONGODB_URI from .env (git-ignored). Reruns are safe: the collection is replaced.
Ran Dec 8, 2026 in 3.3 min: 190,711 documents (136.5 MB data, 65.3 MB on disk, 24.1 MB
indexes on the free M0 tier); MQL counts = DuckDB mart on all 140 brand-years.
"""
import glob
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import duckdb
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

# --group flagged (default, the run above) or famous (the 20 most-reviewed beauty brands of 2022, 2019 and 2022, from
# `infra/submit.sh spark/export_mongo.py famous`). Each group has its own collection; the search
# index has the same name, review_text, in both.
GROUPS = {
    "flagged": dict(expected=190_711, collection="reviews", export="mongo_reviews", years=None, sample=100,
                    brands=["btyms", "imethod", "eaone", "lke", "crystaldeodorant", "albabotanica", "hsi",
                            "vikingrevolution", "irishspring", "cleanclear", "tecunite"]),
    # 10 well-known brands in full. The export (spark/export_mongo.py famous) holds the top 20 of 2022;
    # all 20 needed ~520 MB on their own and hit the free tier's 512 MB quota (Atlas counts
    # uncompressed data + indexes), so the loader keeps these 10 (~300 MB, ~470 MB in total).
    "famous": dict(expected=379_300, collection="famous_reviews", export="mongo_famous", years=[2019, 2022], sample=100,
                   brands=["loreal", "maybelline", "nyx", "revlon", "neutrogena", "dove", "elf", "cerave", "nivea", "wahl"]),
}
GROUP = sys.argv[sys.argv.index("--group") + 1] if "--group" in sys.argv else "flagged"
CFG = GROUPS[GROUP]
EXPECTED, BRANDS = CFG["expected"], CFG["brands"]
SRC = "gs://adsp32030-amazon-reviews/exports/" + CFG["export"]
DST = "local/exports/" + CFG["export"]


QUOTA_GUARD_MB = 495    # stop inserting above this (the M0 free tier blocks all writes at 512 MB)


def mongo_uri():
    for line in open(".env"):
        if line.startswith("MONGODB_URI="):
            return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("MONGODB_URI missing from .env")


def download():
    """Mirror the export locally (same gcloud settings as infra/fetch_local.sh)."""
    os.makedirs(DST, exist_ok=True)
    env = dict(os.environ, CLOUDSDK_STORAGE_SLICED_OBJECT_DOWNLOAD_THRESHOLD="0",
               CLOUDSDK_STORAGE_PROCESS_COUNT="1", CLOUDSDK_STORAGE_THREAD_COUNT="1")
    subprocess.run(["gcloud", "storage", "rsync", "-r", "--delete-unmatched-destination-objects",
                    "--project=adsp32030-finalproject", SRC, DST], check=True, env=env,
                   stdout=subprocess.DEVNULL)
    return sorted(glob.glob(DST + "/part-*.json"))


def in_sample(review_id, pct):
    """Fixed sample: the same reviews on every run (first 8 hex digits of md5 of the review key)."""
    return pct >= 100 or int(hashlib.md5(review_id.encode()).hexdigest()[:8], 16) % 100 < pct


def read_docs(files):
    for f in files:
        for line in open(f, encoding="utf-8"):
            d = json.loads(line)
            if d["brand_key"] not in BRANDS or not in_sample(d["_id"], CFG["sample"]):
                continue
            d["review_ts"] = datetime.strptime(d["review_ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            yield d


def main():
    files = download()
    n_lines = sum(1 for f in files for line in open(f, encoding="utf-8") if json.loads(line)["brand_key"] in BRANDS)
    db = MongoClient(mongo_uri(), serverSelectionTimeoutMS=15000)["beauty"]
    col = db[CFG["collection"]]
    col.drop()

    batch, n_inserted = [], 0
    for d in read_docs(files):
        batch.append(d)
        if len(batch) == 5000:
            n_inserted += len(col.insert_many(batch, ordered=False).inserted_ids); batch = []
            if n_inserted % 50_000 == 0:          # quota guard: never let the free tier block writes again
                st = db.command("dbStats")
                used = (st["dataSize"] + st["indexSize"]) / 1e6
                print(f"inserted {n_inserted:,}; cluster at {used:.0f} MB of 512", flush=True)
                if used > QUOTA_GUARD_MB:
                    print(f"STOPPED: over the {QUOTA_GUARD_MB} MB guard"); batch = []; break
    if batch:
        n_inserted += len(col.insert_many(batch, ordered=False).inserted_ids)

    col.create_index([("brand_key", 1), ("year", 1)])
    col.create_index([("rating", 1)])
    col.create_search_index(SearchIndexModel(name="review_text", type="search", definition={
        "mappings": {"dynamic": False, "fields": {
            "title": {"type": "string", "analyzer": "lucene.english"},
            "text": {"type": "string", "analyzer": "lucene.english"},
            "brand_key": {"type": "token"},
            "year": {"type": "number"},
            "rating": {"type": "number"},
        }}}))

    # --- Checks -------------------------------------------------------------
    n_docs = col.count_documents({})
    mql = {(r["_id"]["b"], r["_id"]["y"]): (r["n"], r["low"]) for r in col.aggregate([
        {"$group": {"_id": {"b": "$brand_key", "y": "$year"}, "n": {"$sum": 1}, "low": {"$sum": "$low_star"}}}])}
    keys = ", ".join(f"'{b}'" for b in BRANDS)
    sql = {(b, y): (n, low) for b, y, n, low in duckdb.sql(f"""
        SELECT brand_key, year, n_reviews, n_low_star FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
        WHERE category = 'Beauty_and_Personal_Care' AND brand_key IN ({keys})
          {f"AND year IN ({', '.join(map(str, CFG['years']))})" if CFG['years'] else ""}""").fetchall()}
    # Expected from the file itself, with the same sample rule (an independent recount, not Atlas)
    want = {}
    for d in read_docs(files):
        k = (d["brand_key"], d["year"]); n, low = want.get(k, (0, 0)); want[k] = (n + 1, low + d["low_star"])
    n_sampled = sum(n for n, _ in want.values())
    diff = [k for k in set(mql) | set(want) if mql.get(k) != want.get(k)]
    checks = [
        (f"export lines for these brands = expected {EXPECTED:,}", n_lines == EXPECTED, n_lines),
        (f"inserted = reviews in the {CFG['sample']}% sample", n_inserted == n_sampled, f"{n_inserted:,} of {n_sampled:,}"),
        (f"documents in beauty.{CFG['collection']}", n_docs == n_sampled, n_docs),
        ("MQL brand x year counts and low-star counts = recount of the export",
         not diff, f"{len(mql)} brand-years, {len(diff)} differ {sorted(diff)[:5]}"),
    ]
    if CFG["sample"] >= 100:      # full load: Atlas must equal Spark's mart exactly
        mart_diff = [k for k in set(mql) | set(sql) if mql.get(k) != sql.get(k)]
        checks.append(("MQL brand x year counts and low-star counts = DuckDB mart", not mart_diff,
                       f"{len(mart_diff)} differ"))
    else:                         # sample: every low-star rate stays within 1.5 points of the full mart rate
        gaps = {k: 100 * abs(mql[k][1] / mql[k][0] - sql[k][1] / sql[k][0]) for k in sql if k in mql}
        worst = max(gaps, key=gaps.get)
        checks.append((f"sample low-star rate within 1.5 pts of the full mart rate (all {len(gaps)} brand-years)",
                       len(gaps) == len(sql) and gaps[worst] <= 1.5, f"worst {worst}: {gaps[worst]:.2f} pts"))
    stats = db.command("collStats", CFG["collection"])
    print(f"collection size: {stats['size'] / 1e6:.1f} MB data, {stats['storageSize'] / 1e6:.1f} MB on disk, "
          f"{stats['totalIndexSize'] / 1e6:.1f} MB indexes")
    print("search index:", [(i["name"], i.get("status")) for i in col.list_search_indexes()])
    print("=== CHECKS ===")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    sys.exit(0 if all(ok for _, ok, _ in checks) else 1)


if __name__ == "__main__":
    main()
