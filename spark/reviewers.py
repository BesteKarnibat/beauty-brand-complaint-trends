"""Gold -> Platinum: who writes the reviews? Reviewer tiers, same-day 5-star bursts, repeat reviewers.

The professor's "graph angle": are a brand's reviews driven by a few heavy reviewers or by suspicious
bursts (possibly paid), and did that change between 2019 and 2022?

Reads (Gold):
  gold/fact_review   49,749,156 deduped reviews (user_id, parent_asin, date, rating, verified)
  gold/dim_product   parent_asin -> brand_key
Definitions:
  reviewer tier  by how many reviews the user wrote across all three categories:
                 1 · 2-4 · 5-19 · 20-99 · 100+   ("power reviewer" = 20+)
  burst          a product-day with >= 10 reviews of which >= 90% are 5 stars (an unusual pile-up of
                 praise on one product in one day; the classic sign of review campaigns)
  repeat         a reviewer with >= 3 reviews of the same brand in the same year
Writes (Platinum):
  results/reviewer_tiers/          CSV, category x tier: users, reviews, share, ratings, verified share
  marts/brand_year_reviewers/      Parquet (coalesce 2), Beauty brand x year with >= 100 reviews:
                                   share of reviews from power / one-time / repeat reviewers, in bursts,
                                   unverified; low-star rate of power reviewers vs everyone else
  results/reviewer_checks/         CSV, the PASS/FAIL checks printed at the end
Shuffles (narrow columns only, no text): groupBy user_id (49.7M rows), groupBy product-day, join
reviews to user tiers on user_id, groupBy user-brand-year, groupBy brand-year (small).
Ran on Dataproc (1 master + 2 n2-standard-4) in 8.0 min (Dec 8, 2026); 8/8 checks passed, incl. the
second engine (All_Beauty burst reviews: Spark 184 = DuckDB 184). 26,870 burst product-days found.
"""
import time
from pyspark.sql import SparkSession, Window, functions as F

spark = SparkSession.builder.appName("reviewers").getOrCreate()
B = "gs://adsp32030-amazon-reviews/"
G = B + "gold/"
R = B + "results/"
CAT = "Beauty_and_Personal_Care"
KNOWN = {"All_Beauty": 694_252, "Beauty_and_Personal_Care": 23_668_855, "Health_and_Household": 25_386_049}
t0 = time.time()
checks = []


def check(name, ok, detail=""):
    checks.append((name, "PASS" if ok else "FAIL", str(detail)))


def save_csv(d, name):
    d.coalesce(1).write.mode("overwrite").option("header", True).csv(R + name)


fact = (spark.read.parquet(G + "fact_review")
        .select("category", "year", "user_id", "parent_asin", "review_date", "rating", "verified_purchase",
                "helpful_vote", "low_star")
        .withColumn("five", (F.col("rating") == 5).cast("int"))
        .withColumn("unverified", (~F.col("verified_purchase")).cast("int")))

# ---------------------------------------------------------------- 1. reviewer tiers (all categories)
users = (fact.groupBy("user_id").agg(F.count("*").alias("user_n"))
             .withColumn("tier", F.when(F.col("user_n") == 1, "1")
                                  .when(F.col("user_n") < 5, "2-4")
                                  .when(F.col("user_n") < 20, "5-19")
                                  .when(F.col("user_n") < 100, "20-99")
                                  .otherwise("100+")))
fu = fact.join(users, "user_id").cache()          # sort-merge join on user_id, 49.7M narrow rows

tiers = (fu.groupBy("category", "tier")
           .agg(F.countDistinct("user_id").alias("users"), F.count("*").alias("reviews"),
                F.avg("rating").alias("avg_rating"), F.avg("five").alias("five_star_share"),
                F.avg("low_star").alias("low_star_share"), F.avg("unverified").alias("unverified_share"),
                F.avg("helpful_vote").alias("avg_helpful_votes"))
           .withColumn("review_share", F.col("reviews") / F.sum("reviews").over(Window.partitionBy("category")))
           .orderBy("category", "tier"))
save_csv(tiers, "reviewer_tiers")

# ---------------------------------------------------------------- 2. same-day 5-star bursts
bursts = (fact.groupBy("parent_asin", "review_date")
              .agg(F.count("*").alias("day_n"), F.sum("five").alias("day_five"))
              .where((F.col("day_n") >= 10) & (F.col("day_five") >= 0.9 * F.col("day_n")))
              .select("parent_asin", "review_date", F.lit(1).alias("burst")))
n_burst_days = bursts.count()
# For the second-engine check (queries/check_reviewers_all_beauty.sql recomputes it in DuckDB)
n_burst_all_beauty = (fact.where(F.col("category") == "All_Beauty")
                          .join(F.broadcast(bursts), ["parent_asin", "review_date"]).count())

# ---------------------------------------------------------------- 3. brand x year (Beauty)
prod = (spark.read.parquet(G + "dim_product").where(F.col("category") == CAT)
             .where(F.col("brand_key").isNotNull()).select("parent_asin", "brand_key"))
bf = (fu.where(F.col("category") == CAT)
        .join(prod, "parent_asin")
        .join(F.broadcast(bursts), ["parent_asin", "review_date"], "left")
        .withColumn("burst", F.coalesce("burst", F.lit(0)))
        .withColumn("power", (F.col("user_n") >= 20).cast("int"))
        .withColumn("one_time", (F.col("user_n") == 1).cast("int")))
repeat = (bf.groupBy("user_id", "brand_key", "year").agg(F.count("*").alias("ub_n"))
            .where("ub_n >= 3").select("user_id", "brand_key", "year", F.lit(1).alias("repeat")))
bf = bf.join(repeat, ["user_id", "brand_key", "year"], "left").withColumn("repeat", F.coalesce("repeat", F.lit(0)))

byr = (bf.groupBy("brand_key", "year")
         .agg(F.count("*").alias("n_reviews"),
              F.avg("power").alias("power_share"), F.avg("one_time").alias("one_time_share"),
              F.avg("repeat").alias("repeat_share"), F.avg("burst").alias("burst_share"),
              F.avg("unverified").alias("unverified_share"), F.avg("five").alias("five_star_share"),
              F.avg(F.when(F.col("power") == 1, F.col("low_star"))).alias("low_star_power"),
              F.avg(F.when(F.col("power") == 0, F.col("low_star"))).alias("low_star_others"))
         .where("n_reviews >= 100")
         .cache())
byr.coalesce(2).write.mode("overwrite").parquet(B + "marts/brand_year_reviewers")

# ---------------------------------------------------------------- 4. checks
per_cat = {r["category"]: r["n"] for r in tiers.groupBy("category").agg(F.sum("reviews").alias("n")).collect()}
for c, k in KNOWN.items():
    check(f"tier table reviews = fact_review rows, {c}", per_cat.get(c) == k, per_cat.get(c))
shares = {r["category"]: r["s"] for r in tiers.groupBy("category").agg(F.sum("review_share").alias("s")).collect()}
check("review shares add up to 1 in every category", all(abs(v - 1) < 1e-9 for v in shares.values()), shares)

mart = (spark.read.parquet(B + "marts/brand_year_metrics").where(F.col("category") == CAT)
             .select("brand_key", "year", F.col("n_reviews").alias("mart_n")))
cmp = byr.join(mart, ["brand_key", "year"], "left")
n_bad = cmp.where("mart_n IS NULL OR mart_n != n_reviews").count()
check("brand-year review counts = brand_year_metrics (Spark mart)", n_bad == 0, f"{byr.count():,} brand-years, {n_bad} differ")
rng = byr.select(*[F.min(c).alias(c + "_min") for c in ["power_share", "burst_share", "repeat_share"]],
                 *[F.max(c).alias(c + "_max") for c in ["power_share", "burst_share", "repeat_share"]]).first()
check("all shares within [0, 1]", all(0 <= v <= 1 for v in rng), dict(rng.asDict()))
check("burst product-days found (info)", True, n_burst_days)
check("All_Beauty reviews in bursts = 184 (DuckDB on the local Gold copy)", n_burst_all_beauty == 184, n_burst_all_beauty)

print("=== Reviewer tiers, Beauty_and_Personal_Care ===")
tiers.where(f"category = '{CAT}'").show(truncate=False)
print("=== Beauty: share of reviews in 5-star bursts and from power reviewers, by year ===")
(bf.groupBy("year").agg(F.count("*").alias("n"), F.avg("burst").alias("burst_share"),
                        F.avg("power").alias("power_share"), F.avg("unverified").alias("unverified_share"))
   .where("year >= 2015").orderBy("year").show())
print("=== Brands with the most burst reviews in 2019 (>= 1,000 reviews) ===")
byr.where("year = 2019 AND n_reviews >= 1000").orderBy(F.desc("burst_share")).show(10)
print("=== CHECKS ===")
for name, status, detail in checks:
    print(f"  [{status}] {name}: {detail}")
save_csv(spark.createDataFrame(checks, "check string, status string, detail string"), "reviewer_checks")
print(f"Elapsed: {(time.time() - t0) / 60:.1f} min")
