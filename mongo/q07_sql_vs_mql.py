"""Query 07: the same number three ways - MQL (MongoDB Atlas), SQL (DuckDB), and Spark's mart.

The number: query 02's headline, for the 11 flagged brands. How many points faster did each
brand's low-star rate rise than its category's, 2019 -> 2022?
    rise_above_category = (brand rate 2022 - category rate 2022) - (brand rate 2019 - category rate 2019)

  1. MQL   - an aggregation pipeline on Atlas beauty.reviews (one document per review)
  2. SQL   - DuckDB on the raw export file (local/exports/mongo_reviews, the same reviews as JSON)
  3. Spark - the brand_year_metrics mart built by spark/build_gold.py (read here with DuckDB)
The category rates (one number per year) come from Spark's results/category_year in all three,
so the comparison tests the brand side: counting, filtering, grouping and the rate.

All three must agree to 1e-9 on every brand. Prints the MQL pipeline and the SQL so they can be
shown side by side.

Usage (repo root, after infra/fetch_local.sh):  .venv/bin/python mongo/q07_sql_vs_mql.py
Result (Dec 8, 2026): 11 of 11 brands match in all three engines to 1e-9, e.g. TecUnite +39.9087,
BTYMS +20.1256, Clean & Clear +9.0336 points (same as query 02).
"""
import json

import duckdb
from pymongo import MongoClient

CAT = "Beauty_and_Personal_Care"
uri = next(l for l in open(".env") if l.startswith("MONGODB_URI=")).split("=", 1)[1].strip().strip("'\"")
col = MongoClient(uri)["beauty"]["reviews"]

cat = dict(duckdb.sql(f"""
    SELECT year, low_star_rate FROM read_csv_auto('local/results/category_year/*.csv')
    WHERE category = '{CAT}' AND year IN (2019, 2022)""").fetchall())

# ---------------------------------------------------------------- 1. MQL
PIPELINE = [
    {"$match": {"year": {"$in": [2019, 2022]}}},
    {"$group": {"_id": {"brand": "$brand_key", "year": "$year"},
                "brand": {"$first": "$brand_name"},
                "n": {"$sum": 1},
                "low": {"$sum": {"$cond": [{"$lte": ["$rating", 2]}, 1, 0]}}}},
    {"$project": {"rate": {"$divide": ["$low", "$n"]}, "n": 1, "brand": 1}},
    {"$group": {"_id": "$_id.brand", "brand": {"$first": "$brand"},
                "r19": {"$max": {"$cond": [{"$eq": ["$_id.year", 2019]}, "$rate", None]}},
                "r22": {"$max": {"$cond": [{"$eq": ["$_id.year", 2022]}, "$rate", None]}}}},
    {"$project": {"brand": 1, "r19": 1, "r22": 1,
                  "rise_above_category": {"$multiply": [100, {"$subtract": [
                      {"$subtract": ["$r22", cat[2022]]}, {"$subtract": ["$r19", cat[2019]]}]}]}}},
    {"$sort": {"rise_above_category": -1}},
]
mql = {d["_id"]: d for d in col.aggregate(PIPELINE)}

# ---------------------------------------------------------------- 2. SQL on the raw export
SQL = f"""
WITH r AS (
  SELECT brand_key, year, AVG(CASE WHEN rating <= 2 THEN 1 ELSE 0 END) AS rate
  FROM read_json_auto('local/exports/mongo_reviews/part-*.json')
  WHERE year IN (2019, 2022)
  GROUP BY brand_key, year)
SELECT r19.brand_key, r19.rate AS r19, r22.rate AS r22,
       100 * ((r22.rate - {cat[2022]}) - (r19.rate - {cat[2019]})) AS rise_above_category
FROM r r19 JOIN r r22 ON r19.brand_key = r22.brand_key AND r19.year = 2019 AND r22.year = 2022
ORDER BY rise_above_category DESC"""
sql = {k: (a, b, c) for k, a, b, c in duckdb.sql(SQL).fetchall()}

# ---------------------------------------------------------------- 3. Spark's mart
spark = {k: (a, b, c) for k, a, b, c in duckdb.sql(f"""
    SELECT b19.brand_key, b19.low_star_rate, b22.low_star_rate,
           100 * ((b22.low_star_rate - b22.cat_low_star_rate) - (b19.low_star_rate - b19.cat_low_star_rate))
    FROM read_parquet('local/marts/brand_year_metrics/*.parquet') b19
    JOIN read_parquet('local/marts/brand_year_metrics/*.parquet') b22
      ON b19.brand_key = b22.brand_key AND b19.category = b22.category
    WHERE b19.category = '{CAT}' AND b19.year = 2019 AND b22.year = 2022
      AND b19.brand_key IN ({", ".join(f"'{k}'" for k in mql)})""").fetchall()}

# ---------------------------------------------------------------- compare
print("MQL pipeline:\n" + json.dumps(PIPELINE, indent=1, default=str)[:1400] + "\n...\n")
print("SQL:" + SQL + "\n")
print(f"Category ({CAT}) low-star rate: 2019 {cat[2019]:.5f}, 2022 {cat[2022]:.5f}\n")
print(f"{'brand':20s} {'2019':>7s} {'2022':>7s} {'MQL':>9s} {'SQL':>9s} {'Spark':>9s}  match")
n_ok = 0
for k, d in mql.items():
    s, p = sql.get(k), spark.get(k)
    ok = (s is not None and p is not None
          and all(abs(x - y) < 1e-9 for x, y in [(d["r19"], s[0]), (d["r22"], s[1]), (d["r19"], p[0]), (d["r22"], p[1])])
          and abs(d["rise_above_category"] - s[2]) < 1e-9 and abs(d["rise_above_category"] - p[2]) < 1e-9)
    n_ok += ok
    print(f"{d['brand'][:20]:20s} {100 * d['r19']:6.1f}% {100 * d['r22']:6.1f}% "
          f"{d['rise_above_category']:+9.4f} {s[2] if s else float('nan'):+9.4f} {p[2] if p else float('nan'):+9.4f}  {ok}")
print(f"\nCHECK: {n_ok} of {len(mql)} brands match in all three engines (to 1e-9) -> "
      f"{'PASS' if n_ok == len(mql) == len(sql) == len(spark) == 11 else 'FAIL'}")
