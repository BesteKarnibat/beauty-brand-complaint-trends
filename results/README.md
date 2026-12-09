# Results (small aggregate CSVs)

Copied from `gs://adsp32030-amazon-reviews/results/`. No review text or user data.

| File | From | What | Clean data? |
|---|---|---|---|
| `category_year.csv` | `spark/build_gold.py` | Reviews and 1–2 star share per category × year (the baseline) | yes, after dedupe |
| `top_brands_beauty.csv` | `spark/build_gold.py` | Top 100 beauty brands after `brand_alias` | yes |
| `brand_alias_merges.csv` | `spark/build_gold.py` | Every brand spelling merged into a top-100 brand, for the hand check | yes |
| `gold_checks.csv` | `spark/build_gold.py` | The 21 PASS/FAIL checks of the Gold build | yes |
| `reviewer_tiers.csv` | `spark/reviewers.py` | Reviewers grouped by how many reviews they wrote: share, ratings, unverified share | yes |
| `reviewer_checks.csv` | `spark/reviewers.py` | The 8 PASS/FAIL checks of the reviewer job | yes |
| `rating_dist.csv` | `spark/eda_metrics.py` | Star-rating distribution per category (the J-shape) | **before dedupe** (~1% repeats) |
| `data_quality.csv` | `spark/eda_metrics.py` | Share of reviews with product info and a brand | **before dedupe** |

`rising_brands_2019_2022.csv` (before dedupe) was removed: query 02 on the clean mart replaces it.
