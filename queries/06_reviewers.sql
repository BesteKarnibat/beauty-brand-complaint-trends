-- Query 06: who drives the reviews, and did it change? (the professor's "graph angle")
-- From spark/reviewers.py (marts/brand_year_reviewers) and the brand mart, for Beauty brands with
-- >= 1,000 reviews in 2019 and 2022, grouped into the 11 slipping brands, the 10 big brands loaded
-- into Atlas, and everyone else. Per group, the 2019 and 2022 share of reviews that were (median per
-- brand; bursts are rare and concentrated, so for them the average and the brands above 1%):
--   burst    - in a same-day 5-star burst on one product (>= 10 reviews, >= 90% 5 stars)
--   power    - by reviewers with 20+ reviews across the three categories
--   repeat   - by reviewers with 3+ reviews of the same brand that year
--   unverif. - not verified purchases
-- Last row: correlations across all brands with how much faster their complaints rose than the
-- category, 2019 -> 2022: their 2019 burst share (did brands that leaned on bursts slip later?), and the
-- change in their power-reviewer and unverified shares.
-- Result (Dec 8, 2026, 260 brands): 5-star bursts mostly disappeared (average 0.47% -> 0.12% of a
--   brand's reviews; brands with > 1% in bursts 27 -> 7) and 2019 bursts do not predict later slipping
--   (corr +0.035). Brands that lost power reviewers slipped more (corr -0.212): power reviewers give far
--   fewer low stars. But the 11 slipping brands rose as much or more without power reviewers
--   (e.g. TecUnite +45.9 pts all reviewers, +47.7 non-power), so their slide is not a reviewer-mix artifact.
WITH b AS (
  SELECT * FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
  WHERE category = 'Beauty_and_Personal_Care'),
r AS (SELECT * FROM read_parquet('local/marts/brand_year_reviewers/*.parquet')),
p AS (
  SELECT b19.brand_key,
         CASE WHEN b19.brand_key IN ('btyms','imethod','eaone','lke','crystaldeodorant','albabotanica','hsi',
                                     'vikingrevolution','irishspring','cleanclear','tecunite') THEN '1 slipping (11)'
              WHEN b19.brand_key IN ('loreal','maybelline','nyx','revlon','neutrogena','dove','elf','cerave',
                                     'nivea','wahl') THEN '2 big brands (10)'
              ELSE '3 all other brands' END AS grp,
         100 * ((b22.low_star_rate - b22.cat_low_star_rate) - (b19.low_star_rate - b19.cat_low_star_rate)) AS rise,
         r19.burst_share AS burst19, r22.burst_share AS burst22,
         r19.power_share AS power19, r22.power_share AS power22,
         r19.repeat_share AS repeat19, r22.repeat_share AS repeat22,
         r19.unverified_share AS unv19, r22.unverified_share AS unv22
  FROM b b19
  JOIN b b22 ON b22.brand_key = b19.brand_key AND b19.year = 2019 AND b22.year = 2022
  JOIN r r19 ON r19.brand_key = b19.brand_key AND r19.year = 2019
  JOIN r r22 ON r22.brand_key = b19.brand_key AND r22.year = 2022
  WHERE b19.n_reviews >= 1000 AND b22.n_reviews >= 1000 OR b19.brand_key = 'tecunite')
SELECT grp AS brand_group, COUNT(*) AS n_brands,
       ROUND(100 * AVG(burst19), 2) AS burst_avg_pct_2019, ROUND(100 * AVG(burst22), 2) AS burst_avg_pct_2022,
       COUNT(*) FILTER (WHERE burst19 > 0.01) AS brands_burst_over_1pct_2019,
       COUNT(*) FILTER (WHERE burst22 > 0.01) AS brands_burst_over_1pct_2022,
       ROUND(100 * MEDIAN(power19), 1)  AS power_pct_2019,  ROUND(100 * MEDIAN(power22), 1)  AS power_pct_2022,
       ROUND(100 * MEDIAN(repeat19), 2) AS repeat_pct_2019, ROUND(100 * MEDIAN(repeat22), 2) AS repeat_pct_2022,
       ROUND(100 * MEDIAN(unv19), 1)    AS unverified_pct_2019, ROUND(100 * MEDIAN(unv22), 1) AS unverified_pct_2022,
       NULL::DOUBLE AS corr_burst19_rise, NULL::DOUBLE AS corr_power_chg_rise, NULL::DOUBLE AS corr_unverified_chg_rise
FROM p GROUP BY grp
UNION ALL
SELECT 'all brands', COUNT(*),
       ROUND(100 * AVG(burst19), 2), ROUND(100 * AVG(burst22), 2),
       COUNT(*) FILTER (WHERE burst19 > 0.01), COUNT(*) FILTER (WHERE burst22 > 0.01),
       ROUND(100 * MEDIAN(power19), 1), ROUND(100 * MEDIAN(power22), 1),
       ROUND(100 * MEDIAN(repeat19), 2), ROUND(100 * MEDIAN(repeat22), 2),
       ROUND(100 * MEDIAN(unv19), 1), ROUND(100 * MEDIAN(unv22), 1),
       ROUND(CORR(burst19, rise), 3), ROUND(CORR(power22 - power19, rise), 3), ROUND(CORR(unv22 - unv19, rise), 3)
FROM p
ORDER BY brand_group
