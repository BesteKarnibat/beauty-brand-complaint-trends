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
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import duckdb
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

EXPECTED = 190_711
BRANDS = ["btyms", "imethod", "eaone", "lke", "crystaldeodorant", "albabotanica", "hsi",
          "vikingrevolution", "irishspring", "cleanclear", "tecunite"]
SRC = "gs://adsp32030-amazon-reviews/exports/mongo_reviews"
DST = "local/exports/mongo_reviews"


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


def read_docs(files):
    for f in files:
        for line in open(f, encoding="utf-8"):
            d = json.loads(line)
            d["review_ts"] = datetime.strptime(d["review_ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            yield d


def main():
    files = download()
    n_lines = sum(1 for f in files for _ in open(f, encoding="utf-8"))
    db = MongoClient(mongo_uri(), serverSelectionTimeoutMS=15000)["beauty"]
    col = db["reviews"]
    col.drop()

    batch, n_inserted = [], 0
    for d in read_docs(files):
        batch.append(d)
        if len(batch) == 5000:
            n_inserted += len(col.insert_many(batch, ordered=False).inserted_ids); batch = []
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
        WHERE category = 'Beauty_and_Personal_Care' AND brand_key IN ({keys})""").fetchall()}
    diff = [k for k in set(mql) | set(sql) if mql.get(k) != sql.get(k)]

    checks = [
        ("export lines = expected 190,711", n_lines == EXPECTED, n_lines),
        ("inserted = export lines", n_inserted == n_lines, n_inserted),
        ("documents in beauty.reviews", n_docs == EXPECTED, n_docs),
        ("MQL brand x year counts and low-star counts = DuckDB mart",
         not diff, f"{len(mql)} brand-years, {len(diff)} differ {sorted(diff)[:5]}"),
    ]
    stats = db.command("collStats", "reviews")
    print(f"collection size: {stats['size'] / 1e6:.1f} MB data, {stats['storageSize'] / 1e6:.1f} MB on disk, "
          f"{stats['totalIndexSize'] / 1e6:.1f} MB indexes")
    print("search index:", [(i["name"], i.get("status")) for i in col.list_search_indexes()])
    print("=== CHECKS ===")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    sys.exit(0 if all(ok for _, ok, _ in checks) else 1)


if __name__ == "__main__":
    main()
