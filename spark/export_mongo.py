"""Gold + Silver -> export for MongoDB Atlas: every review of the 11 flagged beauty brands.

Brands: the top 10 risers from queries/02_rise_above_category.sql plus TecUnite (the biggest
riser, just under the 1,000-review cutoff in 2022). All years, Beauty_and_Personal_Care only.

Reads:
  gold/dim_product   which parent_asins belong to the flagged brands
  gold/fact_review   the deduped review keys (no text)
  parquet/reviews    Silver, for the review title and text
Writes:
  exports/mongo_reviews/   JSON lines, one document per review, 1 file (coalesce(1))

Expected: 190,711 reviews (sum of n_reviews in brand_year_metrics for these brands).
Ran on Dataproc (1 master + 2 n2-standard-4) in 2.3 min (Dec 8, 2026): 190,711 documents,
all unique, all matched their Silver text, per-brand counts = brand_year_metrics.
"""
import sys
import time
from pyspark.sql import SparkSession, functions as F

spark = SparkSession.builder.appName("export_mongo").getOrCreate()
B = "gs://adsp32030-amazon-reviews/"
G = B + "gold/"
CAT = "Beauty_and_Personal_Care"
t0 = time.time()

# Group from the command line (default "flagged", the run documented above):
#   flagged - the 11 brands whose complaints rose fastest, all years       -> exports/mongo_reviews
#   famous  - the 20 most-reviewed beauty brands of 2022, 2019 and 2022 only (to fit the free tier) -> exports/mongo_famous
GROUPS = {
    "flagged": (["btyms", "imethod", "eaone", "lke", "crystaldeodorant", "albabotanica", "hsi",
                 "vikingrevolution", "irishspring", "cleanclear", "tecunite"], None, 190_711, "exports/mongo_reviews"),
    "famous": (["loreal", "revlon", "maybelline", "conair", "neutrogena", "nyx", "philips", "wahl", "kiss", "covergirl",
               "bathbodyworks", "beetlesgelpolish", "dove", "modelones", "sheamoisture", "wetnwild", "elf",
               "essence", "cerave", "nivea"],
               [2019, 2022], 619_369, "exports/mongo_famous"),
}
GROUP = sys.argv[1] if len(sys.argv) > 1 else "flagged"
BRANDS, YEARS, EXPECTED, OUT = GROUPS[GROUP]
year_ok = F.col("year").isin(YEARS) if YEARS else F.lit(True)
print(f"group {GROUP}: {len(BRANDS)} brands, years {YEARS or 'all'} -> {OUT}")
KEY = ["user_id", "parent_asin", "timestamp"]

# Products of the flagged brands: a few thousand rows, broadcast below (no shuffle).
prod = (spark.read.parquet(G + "dim_product")
             .where((F.col("category") == CAT) & F.col("brand_key").isin(BRANDS))
             .join(spark.read.parquet(G + "dim_brand").select("brand_key", "brand_name"), "brand_key")
             .select("parent_asin", "brand_key", "brand_name", "product_title"))

# Deduped review keys (Gold) for those products. Partition pruning reads only the Beauty folder.
fact = (spark.read.parquet(G + "fact_review").where((F.col("category") == CAT) & year_ok)
             .join(F.broadcast(prod), "parent_asin")
             .select(*KEY, "asin", "rating", "low_star", "helpful_vote", "verified_purchase",
                     "review_ts", "year", "text_len", "brand_key", "brand_name", "product_title"))

# Silver rows for the same products, with the text. Filtered before the join, so only
# ~190K rows (with text) cross the shuffle of the join below.
silver = (spark.read.parquet(B + "parquet/reviews").where((F.col("category") == CAT) & year_ok)
               .join(F.broadcast(prod.select("parent_asin")), "parent_asin")
               .select(*[F.col(c).alias("s_" + c) for c in KEY + ["asin", "rating", "helpful_vote"]],
                       "title", "text", F.length("text").alias("s_text_len"), F.lit(1).alias("matched")))

# Match the exact copy Gold kept: same key and the same tie-break columns. Duplicate copies
# are almost always identical, so dropDuplicates on the key after this is only a safety net.
# Null-safe (<=>) so a review with empty text or no vote count still finds its row.
cond = [fact[c].eqNullSafe(silver["s_" + c])
        for c in KEY + ["asin", "rating", "helpful_vote", "text_len"]]
docs = (fact.join(silver, cond, "left")
            .dropDuplicates(KEY)
            .withColumn("_id", F.concat_ws("|", "user_id", "parent_asin", F.col("timestamp").cast("string")))
            .withColumn("review_ts", F.date_format("review_ts", "yyyy-MM-dd'T'HH:mm:ss'Z'"))
            .select("_id", "brand_key", "brand_name", "parent_asin", "asin", "product_title",
                    "user_id", "rating", "low_star", "title", "text", "text_len",
                    "helpful_vote", "verified_purchase", "review_ts", "year", "matched")
            .cache())

docs.drop("matched").coalesce(1).write.mode("overwrite").json(B + OUT)

# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
n = docs.count()
n_ids = docs.select("_id").distinct().count()
n_matched = docs.where(F.col("matched") == 1).count()
mart = (spark.read.parquet(B + "marts/brand_year_metrics")
             .where((F.col("category") == CAT) & F.col("brand_key").isin(BRANDS) & year_ok)
             .groupBy("brand_key").agg(F.sum("n_reviews").alias("mart_n")))
per_brand = docs.groupBy("brand_key").agg(F.count("*").alias("export_n")).join(mart, "brand_key", "full")
bad = per_brand.where("export_n IS NULL OR mart_n IS NULL OR export_n != mart_n").count()

checks = [
    (f"documents = expected {EXPECTED:,}", n == EXPECTED, n),
    ("_id unique", n_ids == n, n_ids),
    ("every document found its Silver row (title/text)", n_matched == n, n_matched),
    (f"per-brand counts = brand_year_metrics ({len(BRANDS)} brands)", bad == 0, f"{bad} brands differ"),
]
print("=== Per brand: export vs mart ===")
per_brand.orderBy(F.desc("export_n")).show(20, truncate=False)
print("=== CHECKS ===")
for name, ok, detail in checks:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
print(f"Elapsed: {(time.time() - t0) / 60:.1f} min")
