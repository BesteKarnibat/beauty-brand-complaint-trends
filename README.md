# Beauty Brand Complaint Trends

**Which beauty brands are getting worse faster than their category, and why?**

> UChicago MS in Applied Data Science · ADSP 32030 Scalable Data Systems & AI Pipelines ·
> Final project · Beste Karnibat · December 2026
>
> **Live dashboard:** [https://beauty-complaint-radar-909556074519.us-central1.run.app](https://beauty-complaint-radar-909556074519.us-central1.run.app) (Cloud Run; the first load after idle takes ~10 s)

A running cloud pipeline over **50.2 million Amazon reviews (26.3 GiB)**: Spark on Google Cloud
Dataproc builds a four-layer lake, DuckDB and MongoDB Atlas analyse it, Claude labels the
complaints, Pub/Sub replays reviews as a live feed, and a Streamlit dashboard ties it together.
Every result comes with a check: a second engine (Spark vs DuckDB, SQL vs MQL) or a known count.

---

## 1. The problem

Retail buyers and distributors decide which beauty brands to stock, reorder and promote. Big
retailers pay for review analytics; smaller buyers see an average star rating, which hides a
brand that is slowly getting worse.

The catch: **the whole category got worse at the same time.** From 2019 to 2022 the share of
1–2 star reviews rose about 6 points in every category we looked at:

| Category | 2019 | 2022 | Change |
|---|---|---|---|
| Beauty & Personal Care | 15.2% | 21.2% | +6.0 pts |
| Health & Household (baseline) | 13.5% | 19.7% | +6.2 pts |
| All Beauty | 19.3% | 25.8% | +6.5 pts |

So a brand whose low-star share rose 6 points did nothing special. The project asks three things:

1. **Who is slipping?** Which brands' low-star share rose **faster than their category**?
2. **Why?** What are their customers complaining about?
3. **Did it matter?** Did those brands lose share afterwards? And are the reviews real, or driven by
   a few heavy reviewers or bursts of suspicious 5-star reviews?

## 2. How

```
rise above category = (brand 2022 − brand 2019) − (category 2022 − category 2019)     [points]
```

- **Find:** compute the low-star share for every brand × category × year in Spark, subtract the
  category, rank (query 02), and look at every year 2015–2023 to see *when* each brand turned.
- **Explain:** load the flagged brands' reviews into MongoDB Atlas, have Claude label 1–2 star
  reviews with one of seven complaint types (query 04), and confirm with Atlas full-text search over
  every low-star review (query 05).
- **Close the loop:** check whether rising complaints were followed by losing share of reviews
  (query 03), and whether the reviews are driven by power reviewers or 5-star bursts (query 06).
- **Check everything twice:** Spark vs DuckDB, SQL vs MQL, Atlas Search vs regex, Spark vs a known count
  (queries 01, 07 and the `check_*` files).

### The choices, and why

Each choice is applied everywhere in the project; the numbers come from the data itself. The dashboard's
Overview shows the same table under "How we chose".

| Choice | Why |
|---|---|
| Measure each brand **against its category** | The whole category rose 6.0 pts from 2019 to 2022; without this, nearly every brand looks worse. |
| **1–2 stars** = a complaint | Clear dissatisfaction; 3 stars is mixed. Claude's labels then say *what* the complaint was. |
| Compare **2019 with 2022** | 2019 is the last full year before COVID: Beauty reviews jumped from 2.6M (2019) to 3.5M (2020), +37%. 2022 is the latest full year (2023 ends in September). The yearly heat strip covers 2015–2023 to show *when* brands turned. |
| **≥ 1,000 reviews** in both years | At 1,000 reviews a brand's low-star share is accurate to about ±2.5 pts (95%); at 100 reviews ±7.8. The risers moved 9–40 pts, so 1,000 keeps them clearly real. |
| → **259 of 122,888 brands** | 104,596 brands (85%) have fewer than 100 reviews in all years combined; 21,866 were reviewed in both years, 2,392 have ≥ 100 in both, 259 have ≥ 1,000 in both. Those 259 still write **28% of 2022 reviews**. |
| **11 slipping brands** | The top 10 risers beyond the category, plus TecUnite (+39.9 pts, 998 reviews in 2022, just under the cutoff). |
| **10 big brands** in Atlas | Well-known names across makeup, skin, hair and tools; more did not fit the free 512 MB tier. |
| **50 Claude labels** per brand and year | About ±11 pts, so complaint shifts under ~15 pts are treated as noise; ~$2 per 1,000 labels. |
| **Clean data first** | 495K duplicate reviews removed; products grouped by parent (not size or color); 51 brand spellings merged. |

## 3. Data sources

[Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) (McAuley Lab, UC San Diego), three
category files of reviews plus product metadata, downloaded from the Hugging Face copy
(`McAuley-Lab/Amazon-Reviews-2023`; the UCSD links return 404).

| Category | Reviews (raw) | After dedupe | Products | Role |
|---|---|---|---|---|
| Beauty_and_Personal_Care | 23,911,390 | 23,668,855 | 1,028,914 | Main category |
| Health_and_Household | 25,631,345 | 25,386,049 | 797,563 | Baseline |
| All_Beauty | 701,528 | 694,252 | 112,590 | Test set and pipeline check |
| **Total** | **50,244,263** | **49,749,156** | **1,939,067** | 26.3 GiB raw |

**Right to use:** released for research; the lab assigns no formal license. Used here for
non-commercial coursework. No review data is stored in this repo (only small aggregate CSVs).
Cite: Hou et al., 2024, *Bridging Language and Items for Retrieval and Recommendation*.

Seven data traps were measured before any analysis (see [`docs/data_traps.md`](docs/data_traps.md)),
for example: there is no review ID and 495,107 rows repeat the same user + product + time;
51.6% of beauty reviews sit on a variant `asin`, so everything groups on `parent_asin`; the brand
lives in two fields; and price is missing for 63% of products.

## 4. Exploratory data analysis

Profiled over all 50.2M reviews in Spark (`spark/eda_traps.py`, `spark/reviewers.py`, saved in
[`results/`](results/)), plus a review-length profile of All_Beauty in DuckDB on the Gold table.

**Shape.** 50,244,263 reviews (10 fields: rating, title, text, user, product, time, helpful votes, verified …) and 1,939,067 products (title, store, price, details …), 2000–2023. Beauty
reviews grew 2.5× from 2015 to 2021 and jumped 37% in 2020; 2023 stops in September.

![Rating mix and review length](docs/img/eda_distributions.png)

**Distributions.** Ratings are J-shaped: 65% of Beauty reviews are 5 stars and 17% are 1–2 stars,
so a low-star review is a rare, strong signal and its *share* is what moves (the average fell only
4.22★ → 3.96★ from 2019 to 2022 while the low-star share rose 15.2% → 21.2%). Review length
(All_Beauty, 694,252 reviews): median 102 characters, 90th percentile 386, longest 14,989; 10.7%
are under 20 characters (Spark measured ~10.5% in every category: the two engines agree).

![Missing values and outliers](docs/img/eda_missing_outliers.png)

**Missing values.** Price is missing for 63% of beauty products, the brand is only in the `store`
field for 27.7% and missing from both for 2.7%; 8.9% of reviews are unverified and 1.0% are
duplicate rows (no review ID). After joining products, 97.96% of Beauty reviews have a brand and
100% have product info ([`results/data_quality.csv`](results/data_quality.csv)).

**Outliers.** Accounts with 100+ reviews write 3% of reviews, are 80% unverified and give 1–2 stars
6.3% of the time vs 23.1% for one-time reviewers ([`results/reviewer_tiers.csv`](results/reviewer_tiers.csv)).
26,870 product-days have a sudden burst of 5-star reviews. Helpful votes are extremely skewed: 73% of
reviews have none, the 99.9th percentile is 62 and the maximum is 646. Brand names include junk
spellings (Rëvlóñ, Conair', Kiss--, Dove®).

![Category trend and brand long tail](docs/img/eda_category_and_brands.png)

**What surprised us, and what it changed:**

| Finding | Design decision |
|---|---|
| Every category's low-star share rose ~6 pts, 2019 → 2022 | Measure each brand's rise **above its category**, not its raw rise |
| 85% of 122,888 brands have under 100 reviews in all years | Keep brands with **≥ 1,000 reviews** in both years (259 brands, 28% of 2022 reviews) |
| The top 10 brands write only 7.5% of Beauty reviews | No single brand drives the category baseline |
| 495,107 repeated rows, 51.6% of reviews on variants, two brand fields | Dedupe, group on `parent_asin`, merge brand spellings in Gold |
| 63% of prices missing | Outcome is **share of reviews**, not revenue |
| Heavy reviewers are kinder; 5-star bursts exist | Query 06 re-tests the findings without them |
| 2020 jump, 2023 partial | Headline is **2019 vs 2022**; 2023 shown as partial |

Full trap list: [`docs/data_traps.md`](docs/data_traps.md).

## 5. Architecture

![Architecture: ingest, store, transform, query and AI, serve](docs/img/architecture.png)

The same flow as text:

```
 Hugging Face (6 JSONL files, 26.3 GiB)
    │  resumable curl on a VM (Cloud Shell was too slow), then upload
    ▼
 Google Cloud Storage  gs://adsp32030-amazon-reviews   (one bucket, us-central1)
    raw/       BRONZE    as delivered, never modified
    │  Spark on Dataproc (1 master + 2 n2-standard-4; created per job, deleted after)
    ▼
    parquet/   SILVER    explicit schema, typed, partitioned by category/year
    ▼
    gold/      GOLD      star schema: fact_review (deduped) + dim_product / dim_brand / brand_alias /
                         dim_category / dim_date
    ▼
    marts/     PLATINUM  brand × category × year metrics, reviewer metrics
    results/             category baseline, reviewer tiers, every job's PASS/FAIL checks
    exports/             review documents for Atlas
    │
    ├──► DuckDB (local)          analysis queries 01–03, 06 and the "ask it twice" checks
    ├──► MongoDB Atlas (M0)      reviews of 21 brands + Atlas Search index      (queries 04, 05, 07)
    │       ▲         ▲
    │       │         └── Claude API (Opus 5.5, Message Batches): 2,100 complaint labels
    │       └──────────── Pub/Sub topic reviews-live ← replay of 2023 reviews (live feed)
    ▼
 Streamlit dashboard  "Beauty Complaint Radar"  on Cloud Run (public URL). DuckDB reads the Platinum
                      Parquet/CSV straight from GCS; Atlas via a read-only user from Secret Manager;
                      the live tab refreshes every 2 s
```

**Platforms used:** Google Cloud (Cloud Storage, Dataproc/Spark, Pub/Sub, Cloud Run, Secret Manager),
MongoDB Atlas with Atlas Search, DuckDB, and the Claude API. **Big data:** 50.2M reviews processed on a multi-machine
Spark cluster; the main jobs run in 2–9 minutes.

**Performance and cost.** Silver is Parquet partitioned by category and year, so jobs and queries
read only the partitions they need. Review text is dropped before the dedupe shuffle (only its length
crosses it), the small product table is broadcast into the join, schemas are explicit (no inference
pass over 50M rows), and marts are coalesced to a few files. Each Spark job runs in 2–9 minutes on
1 master + 2 n2-standard-4 workers, and the cluster is deleted after every job; Cloud Run scales to
zero. The live feed's lag fell from 52 s to 4.0 s (median) by writing to Atlas in 0.5 s batches.

## 6. Layers and data model

| Layer | Where | What | Checks |
|---|---|---|---|
| Bronze | `raw/` | 3 review + 3 metadata JSONL files | sizes match Hugging Face; last line of each file is complete JSON |
| Silver | `parquet/` | explicit schema (never inferred), ms → timestamp, partitioned by category/year | All_Beauty 701,528 rows = dataset site |
| Gold | `gold/` | star schema below, duplicates removed, brand spellings merged | 495,107 duplicates removed = measured count; join keeps every row; 100% of reviews find a product |
| Platinum | `marts/`, `results/` | brand × year metrics, category baseline, reviewer tiers | Spark = DuckDB on all 24 All_Beauty years; 21/21 and 8/8 job checks |

**Star schema** (`spark/build_gold.py`, `spark/reviewers.py`):

| Table | One row = | Notes |
|---|---|---|
| `fact_review` | one review (49,749,156) | key user + product + time; the copy with most helpful votes kept |
| `dim_product` | one product (1,939,067) | `parent_asin`, brand, title, price |
| `brand_alias` | one raw brand spelling | 51 spellings merged into the top 100 brands (L'Oréal Paris → L'Oréal, Norelco → Philips) |
| `dim_brand`, `dim_category`, `dim_date` | brand / category / day | |
| `brand_year_metrics` (mart) | brand × category × year | low-star rate, category rate, share of category reviews |
| `brand_year_reviewers` (mart) | brand × year | power / one-time / repeat reviewer shares, 5-star burst share |

**MongoDB Atlas** (`beauty` database, free M0 tier, ~479 of 512 MB used): `reviews` (190,711 reviews of
the 11 slipping brands, all years), `famous_reviews` (379,300 reviews of 10 big brands, 2019 and 2022),
`complaint_label` and `famous_complaint_label` (2,100 Claude labels), `live_reviews` and
`live_brand_stats` (the Pub/Sub feed). Search index `review_text` on title and text.
More detail: [`docs/data_model.md`](docs/data_model.md).

## 7. Analysis: the queries

| # | Query | Engine | Question | Answer |
|---|---|---|---|---|
| 01 | [`01_ask_twice_all_beauty.sql`](queries/01_ask_twice_all_beauty.sql) | DuckDB | Do DuckDB and Spark agree? | All 24 years match (694,252 reviews) |
| 02 | [`02_rise_above_category.sql`](queries/02_rise_above_category.sql) | DuckDB | Who got worse faster than the category? | BTYMS +20.1, IMethod +13.4, EAONE +11.6 … (TecUnite +39.9) |
| 03 | [`03_complaints_vs_share.sql`](queries/03_complaints_vs_share.sql) | DuckDB | Did rising complaints cost share? | Not in the same period; the year after, ~2× more share lost |
| 04 | [`q04_complaint_mix.py`](mongo/q04_complaint_mix.py) | MQL | What were the complaints? | Formula change, packaging, "doesn't work" by brand |
| 05 | [`q05_search_phrases.py`](mongo/q05_search_phrases.py) | Atlas Search | Same answer from every low-star review? | Yes, over 10,325 reviews |
| 06 | [`06_reviewers.sql`](queries/06_reviewers.sql) | Spark + DuckDB | Who writes the reviews? Paid bursts? | Slipping brands' rise is real customers, not reviewer mix |
| 07 | [`q07_sql_vs_mql.py`](mongo/q07_sql_vs_mql.py) | MQL + SQL + Spark | Same number in three engines? | 11 of 11 brands match to 1e-9 |

Run a SQL query with `.venv/bin/python queries/run.py queries/<file>.sql` and a MongoDB one with
`.venv/bin/python mongo/<file>.py`. More in [`queries/README.md`](queries/README.md).

## 8. Findings

Full tables and checks: [`docs/results_so_far.md`](docs/results_so_far.md).

1. **Everything got worse.** Low-star share rose ~6 points in every category, 2019 → 2022.
2. **A few brands got worse much faster.** Beyond the category's rise: TecUnite **+39.9** points,
   BTYMS +20.1, IMethod +13.4, EAONE +11.6, CRYSTAL Deodorant and LKE +10.9, Alba Botanica +10.7,
   HSI +10.4, Viking Revolution +10.3, Irish Spring +10.1, Clean & Clear +9.0 (query 02; removing
   duplicates moved every rate by 0.5 points or less).
3. **Three different reasons** (Claude labels on 1,100 low-star reviews, query 04):
   - *"It doesn't work"* for nail and lash brands: TecUnite 38% → 74%, LKE 62% → 94% of low-star reviews.
   - A **formula change** at Irish Spring (4% → 34%, "the recently revised Aloe Mist formula") and
     Clean & Clear (0% → 18%).
   - A **packaging** problem at Alba Botanica (14% → 46%): spray sunscreens that would not spray.
   - Skin reactions went *down* (9% → 5%).
4. **Search agrees** (query 05): over all 10,325 low-star reviews, "new formula" mentions at Irish Spring
   rose 1.5 → 10.4 per 100 and sprayer complaints at Alba Botanica 5.5 → 31.2 per 100.
5. **When they turned** (every year, 2015–2023): WAHL has been worse than its category every year since
   at least 2015; NYX turned in 2020; Irish Spring was 10 points *better* than the category in 2021 and
   worse in 2022, the year of the formula change.
6. **Big brands mostly move with the category.** L'Oréal is only +0.4 points beyond it; NIVEA is the best
   big brand (−6.0 points vs the category in 2022), WAHL the worst (+10.8). Their complaints lean to
   smell/texture (25% vs 13%) and irritation (11% vs 7%).
7. **It matters, a year later** (query 03, 259 brands): in the same period, complaint rise and share
   change are unrelated (corr −0.006). In the year after, the brands whose complaints rose most lost
   **about twice as much share** (−20% vs −10%; corr −0.17, p < 0.01). Real but small.
8. **The rise is real customers, not reviewer mix** (query 06). The 100+ review crowd (4,994 people) is
   80% unverified and gives low stars only 6.3% of the time, vs 23.1% for one-time reviewers, so losing
   them raises a brand's low-star share. But every one of the 11 slipping brands rose **as much or more**
   without power reviewers (TecUnite +45.9 → +47.7). Same-day 5-star bursts mostly disappeared
   (27 brands over 1% in 2019, 7 in 2022) and do not predict slipping.
9. **Live:** replaying the 11 brands' 7,584 reviews from 2023 through Pub/Sub, TecUnite kept getting worse
   (69.6% low-star vs 63.4% in 2022) while most others eased.

## 9. Conclusions (for a buyer)

- **Judge a brand against its category, not against last year.** Almost every brand's low-star share
  rose; measured against the category, only a short list stands out (11 brands rose 9–40 points faster).
- **A rising complaint rate is an early warning, not a verdict.** It came *before* share loss, by about a
  year, and explains only a small part of it (~3%).
- **The reason decides the response.** A formula change (Irish Spring) or a broken sprayer (Alba
  Botanica) is a specific, fixable problem worth raising with the brand; "it doesn't work" across
  cheap nail and lash products (BTYMS, LKE, TecUnite) is a product-quality problem.
- **Big names are mostly safe bets that track the category**, with exceptions worth watching
  (WAHL, NYX) and some that beat it (NIVEA, Dove, CeraVe, e.l.f.).

## 10. Checks: every number twice

| What | First engine | Second engine / known count | Result |
|---|---|---|---|
| Raw row counts | Spark | dataset site (All_Beauty 701,528) | match |
| Duplicates removed | Spark | measured earlier with a different method (495,107) | match |
| Yearly counts and rates, All_Beauty | Spark | DuckDB, raw and deduped (queries 01, `check_dedupe`) | 24/24 years |
| Share of category reviews | Spark mart | Spark SQL on the Gold tables | top 5 brands, 1e-12 |
| Query 03 medians and correlations | DuckDB | plain Python | match |
| Brand × year counts in Atlas | MQL | DuckDB on the Spark mart | 140 + 20 brand-years |
| Query 02 headline, 11 brands | MQL | SQL and Spark (query 07) | 11/11, 1e-9 |
| Complaint-phrase counts | Atlas Search | DuckDB regex on the same file | +6% / −1.5% (analyzer differences) |
| 5-star burst reviews, All_Beauty | Spark | DuckDB (`check_reviewers`) | 184 = 184 |
| Live feed counters | MQL | DuckDB on the export | 7,584, 11/11 brands |

Checks also caught real bugs, which are written up in [`docs/PROGRESS.md`](docs/PROGRESS.md): the English
analyzer dropping stop words ("not the same" matched every "same"), a download tool silently leaving a
partial copy, old local files being counted twice, and the Atlas free tier blocking writes at 512 MB.

## 11. Dashboard: Beauty Complaint Radar

**Live:** [https://beauty-complaint-radar-909556074519.us-central1.run.app](https://beauty-complaint-radar-909556074519.us-central1.run.app)

It runs on **Cloud Run** (`infra/deploy_dashboard.sh`: built from the `Dockerfile` with Cloud Build, scales to
zero when idle). In the cloud, **DuckDB reads the Platinum files directly from GCS** (`DATA_ROOT=gs://…`,
through `gcsfs` with the service account), so the same query files run locally and in the cloud with
identical results. Atlas is reached as a **read-only** user whose URI lives in Secret Manager
(`infra/dashboard_secret.sh`). Locally: `.venv/bin/streamlit run dashboard/app.py`.

Tabs in story order; the three tabs that need it have a filter bar (brand group, plus brand on the
deep-dive), kept in sync: **Overview** (categories
over time, the fastest risers, leaderboards) · **Big brands** (top 20 report card: points vs the
category, grade, trend) · **Through the years** (heat strip 2015–2023 with turning points) · **Brand
deep-dive** (when it broke, complaint mix, customer quotes, review search) · **Complaint map** (brands ×
complaint types, plus the Atlas Search check) · **Did it matter?** (259-brand scatter, quarter bars, and
*who writes the reviews*: reviewer tiers and the rise without power reviewers) · **Live feed** (Pub/Sub,
refreshes every 2 seconds) · extras: **Face-off** and **Guess the brand**. Colors were validated for
color-blind readers; every chart has a table view.

## 12. How to run

Prerequisites: a GCP project and bucket (`infra/config.sh`), `gcloud` logged in, a MongoDB Atlas
cluster with its URI in `.env` as `MONGODB_URI`, and `ant auth login` (or `ANTHROPIC_API_KEY`) for the
labeling step.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
source infra/config.sh
bash infra/01_setup_gcp.sh                       # once: APIs, bucket, IAM
# Bronze: run infra/02_download_to_gcs.sh on a VM (see the comments in the file)

bash infra/cluster_create.sh                     # ~2 min; deletes itself after 1 h idle
bash infra/submit.sh spark/to_parquet.py         # Bronze -> Silver            (~5 min)
bash infra/submit.sh spark/build_gold.py         # Silver -> Gold -> Platinum  (~9 min)
bash infra/submit.sh spark/reviewers.py          # reviewer marts              (~8 min)
bash infra/submit.sh spark/export_mongo.py       # 11 slipping brands for Atlas
bash infra/submit.sh spark/export_mongo.py famous  # big brands for Atlas
bash infra/cluster_delete.sh                     # always; confirms 0 clusters, 0 VMs

bash infra/fetch_local.sh                        # marts + results + checks -> local/
.venv/bin/python queries/run.py queries/02_rise_above_category.sql

.venv/bin/python mongo/load_reviews.py                     # -> Atlas beauty.reviews
.venv/bin/python mongo/load_reviews.py --group famous      # -> beauty.famous_reviews
.venv/bin/python mongo/label_complaints.py --test 10       # then --run, then --collect (costs ~$2)
.venv/bin/python mongo/q04_complaint_mix.py

bash infra/pubsub_create.sh                                # live feed; then, in two terminals:
.venv/bin/python mongo/stream_subscribe.py --reset
.venv/bin/python mongo/stream_publish.py --rate 50
bash infra/pubsub_delete.sh

.venv/bin/streamlit run dashboard/app.py                   # local
bash infra/dashboard_secret.sh                             # read-only Atlas URI -> Secret Manager
bash infra/deploy_dashboard.sh                             # -> Cloud Run, prints the public URL
```

**Cost:** Dataproc only while a job runs (each cluster deleted afterwards), Atlas on the free tier,
Pub/Sub and Cloud Run inside their free tiers (the dashboard scales to zero), and about **$4.20** of Claude API calls in total (two labeling batches of
1,100 and 1,000 reviews plus two 10-review tests).

## 13. Using AI agents

Claude Code (Opus) worked in this repo as a pair programmer: it wrote and ran the Spark jobs, the
queries, the MongoDB and Pub/Sub scripts and the dashboard, under rules I set and reviewed.
How it was controlled:

- **[`CLAUDE.md`](CLAUDE.md)**: the repo rules it reads first. Never touch `raw/`; never commit data or
  secrets; **ask before creating anything that costs money**; show the diff before running a job and the
  output after; explain what crosses the Spark shuffle; always delete the Dataproc cluster and confirm;
  give every new number a second-engine check.
- **[`.claude/skills/`](.claude/skills/)**: step-by-step procedures it must follow.
  `spark-dataproc-job` (create → submit → verify → delete, schema and partition rules, the checks every job
  prints) and `review-complaint-labeling` (the seven labels, the sample, privacy: only title and text go
  to the model, and the hand check).
- **The Claude API itself** labels complaints: `claude-opus-5-5` at low effort with a JSON schema, sent as
  Message Batches at half price, tested on 10 reviews and approved before each paid run.
- **I approved every cost**: each Dataproc cluster, each labeling batch, the Pub/Sub topic, and the Atlas
  loads.
- **Every result was checked**, and the checks caught several of Claude's own mistakes (listed in
  section 10).

## 14. Limitations and future work

- **Reviews stand in for sales.** "Share of reviews" is a proxy; Amazon sales data is not public.
- **2023 is partial** (the data ends in September), so 2019 and 2022 are the headline years; the yearly
  view shows *when*, the two-snapshot comparison measures *how much*.
- **Atlas holds 21 brands**, because the free tier is 512 MB. The 10 big brands are loaded for 2019 and
  2022 only.
- **Claude labels are a sample** (50 per brand-year; one review = 2 points). A hand check of 150 labels
  against my own reading is in progress (`mongo/hand_check.py`).
- **Future work:** validate complaints against FDA cosmetic adverse-event reports; stream through Spark
  Structured Streaming instead of directly into Atlas; add price tiers once price coverage improves.

## Repo layout

| Path | What it is |
|---|---|
| [`infra/`](infra/) | GCP setup, download, Dataproc and Pub/Sub create/submit/delete scripts |
| [`spark/`](spark/) | Spark jobs (Bronze → Silver → Gold → Platinum, reviewers, Atlas exports) |
| [`queries/`](queries/) | DuckDB queries 01–03, 06 and the cross-checks, with a runner |
| [`mongo/`](mongo/) | Atlas loaders, Claude labeling, queries 04, 05, 07, the Pub/Sub feed |
| [`dashboard/`](dashboard/), [`Dockerfile`](Dockerfile) | The Streamlit dashboard and its Cloud Run container |
| [`results/`](results/) | Small aggregate CSVs (no review data) |
| [`docs/`](docs/) | Progress log, data model, data traps, findings, check-in deck; `img/` holds the README figures |
| [`CLAUDE.md`](CLAUDE.md), [`.claude/skills/`](.claude/skills/) | Rules and procedures for the AI agent |
