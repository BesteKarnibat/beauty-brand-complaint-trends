# Queries

Each file is one "meaty query" for the final project. Run from the repo root after
`infra/fetch_local.sh`:

```bash
python queries/run.py queries/02_rise_above_category.sql
```

| # | File | Question | Status |
|---|------|----------|--------|
| 1 | `01_ask_twice_all_beauty.sql` | Do DuckDB and Spark agree (on the clean Gold data)? | Done: all 24 years match |
| 2 | `02_rise_above_category.sql` | Which brands got worse faster than their category? | Done |
| check | `check_dedupe_all_beauty.sql` | Does DuckDB's dedupe match Spark's? | Done: all 24 years match |
| 3 | `03_complaints_vs_share.sql` | Did rising-complaint brands lose share of reviews? | Done: not in the same window; yes, one year later (corr -0.17) |
| 4 | `../mongo/q04_complaint_mix.py` | Complaint mix per brand, 2019 vs 2022 (MongoDB aggregation on Claude labels) | Done: see Finding 5 |
| 5 | `../mongo/q05_search_phrases.py` | Atlas Search: complaint phrases by brand, 2019 vs 2022 | Done: see Finding 6 |
| 6 | `06_reviewers.sql` | Reviewer concentration and same-day 5-star bursts (from `spark/reviewers.py`) | Done: see Finding 9 |
| 7 | `../mongo/q07_sql_vs_mql.py` | Same number in MQL (Atlas), SQL (DuckDB) and Spark | Done: 11 of 11 brands match to 1e-9 |
