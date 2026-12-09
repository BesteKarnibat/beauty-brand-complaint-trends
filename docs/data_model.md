# Data model

## Layers

| Layer | What happens | Where it lives | Checks |
|---|---|---|---|
| Bronze | Raw JSONL from Hugging Face, never edited | `raw/reviews/`, `raw/meta/` (26.3 GiB) | File sizes match Hugging Face; last line of each file is complete JSON |
| Silver | Explicit schema; ms → timestamp; only needed product fields; partitioned by category and year | `parquet/reviews/`, `parquet/meta/` | All_Beauty 701,528 rows = dataset site; every product in exactly one category |
| Gold | Star schema, duplicates removed, brand spellings merged (`spark/build_gold.py`) | `gold/` | 495,107 duplicates removed = measured count; join keeps every row; 100% of reviews find a product |
| Platinum | Brand × category × year metrics, category baseline, reviewer metrics (`build_gold.py`, `reviewers.py`) | `marts/`, `results/` | Spark = DuckDB on all 24 All_Beauty years; every job prints PASS/FAIL checks |

All in one bucket (`gs://adsp32030-amazon-reviews`), one region (`us-central1`).

## Star schema

| Table | One row = | Key | Joins to | Status |
|---|---|---|---|---|
| fact_review | one review (49,749,156 after dedupe) | user_id + parent_asin + timestamp | dim_product, dim_date, dim_category | Built (Gold) |
| dim_product | one product (1,939,067) | parent_asin | brand_alias | Built (Gold) |
| brand_alias | one raw brand spelling | brand_raw | dim_brand | Built: 51 spellings merged into the top 100 brands |
| dim_brand | one cleaned brand | brand_sk (hash of brand_key) | (parent company, price tier: future work) | Built |
| dim_date | one day | review_date | year, month | Built (Gold) |
| dim_category | one category file | category | beauty or baseline | Built (Gold) |
| complaint_label | one labeled review (Claude) | review key (MongoDB) | fact_review | Built: 1,100 + 1,000 in Atlas |
| brand_year_reviewers | brand × year | brand_key + year | brand_year_metrics | Built (`spark/reviewers.py`) |
| brand_year_metrics | brand × category × year | brand_key + category + year | category_year | Built |
| category_year | category × year | category + year | brand_year_metrics | Built |

**How it answers the question:** `brand_year_metrics` minus `category_year` = how much
faster a brand got worse than its category. `complaint_label` adds *what* the complaint was.

## Field notes

- **Brand** = `coalesce(details.Brand, store)`, then `brand_key` = lowercase, accents
  translated, non-alphanumerics removed. Groups "Rëvlóñ" with "Revlon", but not
  "L'Oréal Paris" with "L'Oréal" (that needs `brand_alias`).
- **low_star** = rating ≤ 2. A stand-in for "complaint" until Claude labels reviews.
- **Review key is not unique:** ~1.0% repeats. Dedupe in Silver.
- Review text stays in Parquet for Spark; only sampled reviews go to MongoDB.
