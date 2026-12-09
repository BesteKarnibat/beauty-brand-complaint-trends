-- Second engine for spark/reviewers.py: All_Beauty reviews that fall in a same-day 5-star burst
-- (a product-day with >= 10 reviews, >= 90% of them 5 stars), recomputed in DuckDB on the local
-- Gold copy. Spark prints the same count as a check; both must be 184.
WITH f AS (
  SELECT * FROM read_parquet('local/gold/fact_review/category=All_Beauty/*/*.parquet', hive_partitioning = true)),
days AS (
  SELECT parent_asin, review_date, COUNT(*) AS n, SUM(CASE WHEN rating = 5 THEN 1 ELSE 0 END) AS five
  FROM f GROUP BY 1, 2)
SELECT COUNT(*) FILTER (WHERE n >= 10 AND five >= 0.9 * n) AS burst_days,
       SUM(n) FILTER (WHERE n >= 10 AND five >= 0.9 * n)   AS burst_reviews,
       SUM(n) FILTER (WHERE n >= 10 AND five >= 0.9 * n) = 184 AS match_spark_check
FROM days
