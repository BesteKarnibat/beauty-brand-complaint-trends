# Beauty Complaint Radar: Which Beauty Brands Are Getting Worse, and Why?

<div align="center">

![Spark](https://img.shields.io/badge/Apache_Spark-3.5-E25A1C?style=for-the-badge&logo=apachespark&logoColor=white)
![Google Cloud](https://img.shields.io/badge/Google_Cloud-Dataproc_·_GCS_·_Pub%2FSub_·_Cloud_Run-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB_Atlas-Atlas_Search-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFC000?style=for-the-badge&logo=duckdb&logoColor=black)
![Claude](https://img.shields.io/badge/Claude_API-Opus_5.5-D97757?style=for-the-badge&logo=anthropic&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-Cloud_Run-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)

</div>

---

<div align="center">

**An end-to-end cloud pipeline over 50.2 million Amazon reviews (26.3 GiB) that finds the beauty brands whose
complaints are rising faster than their category, explains why with Claude and Atlas Search, and checks
every number with a second engine.**

**[▶ Live dashboard](https://beauty-complaint-radar-909556074519.us-central1.run.app)** ·
**[📑 Slides (PDF)](Final_Project_Presentation.pdf)** ·
**[🗂 Progress log](docs/PROGRESS.md)**

**Author:** Beste Karnibat · UChicago MS in Applied Data Science · ADSP 32030 Scalable Data Systems & AI Pipelines · December 2026

</div>

---

## Contents

1. [Project overview](#project-overview)
2. [Key findings](#key-findings)
3. [Architecture](#architecture)
4. [Data sources and challenges](#data-sources-and-challenges)
5. [Exploratory data analysis](#exploratory-data-analysis)
6. [Method and choices](#method-and-choices)
7. [Data model: four layers and a star schema](#data-model-four-layers-and-a-star-schema)
8. [Queries](#queries)
9. [Findings in detail](#findings-in-detail)
10. [Checks: every number twice](#checks-every-number-twice)
11. [Dashboard](#dashboard)
12. [Getting started](#getting-started)
13. [Project structure](#project-structure)
14. [How the AI agent was controlled](#how-the-ai-agent-was-controlled)
15. [Skills demonstrated](#skills-demonstrated)
16. [Use cases](#use-cases)
17. [Limitations and future work](#limitations-and-future-work)
18. [Data sources, license and acknowledgments](#data-sources-license-and-acknowledgments)

---

## Project overview

**Who has the problem:** retail buyers and distributors who decide which beauty brands to stock, reorder and
promote. Big retailers pay for review analytics; smaller buyers see an average star rating.

**Why it matters:** the average hides decline. From 2019 to 2022 the Beauty average slipped only a quarter
star (4.22★ → 3.96★) while the share of 1–2 star reviews rose from 15.2% to 21.2%: one review in five is now
a complaint. And **the whole category got worse at once**, so a brand that rose 6 points did nothing special.

**What a good answer changes:** a buyer can cut or renegotiate a slipping brand about a year before it loses
share, and knows the reason: a fixable formula change or broken sprayer, or a product that simply doesn't work.

**The four questions**

| | Question | Answered by |
|---|---|---|
| 1 | **Who is slipping?** Whose 1–2 star share rose faster than their category's? | Spark + DuckDB (query 02) |
| 2 | **Why?** What are their customers complaining about? | Claude labels + MQL + Atlas Search (queries 04, 05) |
| 3 | **Does it matter?** Did those brands lose share afterwards? | DuckDB window functions (query 03) |
| 4 | **Is it real?** Or driven by heavy reviewers and 5-star bursts? | Spark over 49.7M reviews (query 06) |

**The solution integrates:**
- **50,244,263 reviews and 1,939,067 products** from three Amazon categories (Beauty, Health as a baseline, All Beauty as a test set)
- A **four-layer lake** (Bronze → Silver → Gold → Platinum) built by **Spark on Dataproc**
- **570,011 review documents in MongoDB Atlas** with a full-text **Atlas Search** index
- **2,100 complaint labels** from the **Claude API**, checked by Atlas Search and by blind hand labels
- **Claude over the MongoDB MCP server**: plain-English questions answered straight from Atlas, read-only
- A **Pub/Sub live feed** replaying 2023 reviews into Atlas
- A public **Streamlit dashboard on Cloud Run** with 9 tabs

---

## Key findings

<table>
<tr>
<td width="25%" align="center" valign="top">
<h3>🔴 11 brands slipping</h3>
<b>9–40 pts</b> worse than their category, 2019 → 2022<br/><br/>
<b>TecUnite</b> +39.9<br/>17.5% → 63.4% low-star<br/><br/>
<b>BTYMS</b> +20.1<br/>12.0% → 38.2%
</td>
<td width="25%" align="center" valign="top">
<h3>🧪 3 causes</h3>
<b>Formula change</b><br/>Irish Spring 4% → 34%<br/><br/>
<b>Broken sprayers</b><br/>Alba Botanica 14% → 46%<br/><br/>
<b>"Doesn't work"</b><br/>LKE 62% → 94%
</td>
<td width="25%" align="center" valign="top">
<h3>⏱ 1 year early</h3>
No link in the same period<br/>(r = −0.006)<br/><br/>
The year after, the biggest risers lost<br/><b>~2× the share</b><br/>(−20% vs −10%; r = −0.17, t = −2.84)
</td>
<td width="25%" align="center" valign="top">
<h3>✅ Real customers</h3>
<b>11 / 11</b> brands rise as much or more<br/>without power reviewers<br/><br/>
5-star bursts faded<br/>(27 → 7 brands over 1%)<br/>and don't predict slipping
</td>
</tr>
</table>

For contrast, **most big brands simply track their category**: of the 20 most-reviewed brands, most are within
±3 points of it; NIVEA beats it by 6.0 points, and WAHL trails it by 10.8 and has every year since 2015.

<div align="center">
<img src="docs/img/dashboard_overview.png" width="900" alt="Beauty Complaint Radar dashboard, Overview tab"/>
<br/><sub>The Overview tab of the live dashboard</sub>
</div>

---

## Architecture

![Architecture: ingest, store, transform, query and AI, serve](docs/img/architecture.png)

```mermaid
graph LR
    HF[Hugging Face<br/>6 JSONL · 26.3 GiB] --> VM[Compute Engine VM]
    VM --> B[(GCS Bronze<br/>raw files)]
    B --> SP{{Spark on Dataproc}}
    SP --> S[(Silver<br/>Parquet)]
    SP --> G[(Gold<br/>star schema)]
    SP --> P[(Platinum<br/>marts)]
    SP --> EX[(Exports<br/>review documents)]
    P --> DK[DuckDB<br/>SQL]
    EX --> AT[(MongoDB Atlas<br/>+ Atlas Search)]
    AT <--> CL[Claude API<br/>complaint labels]
    PS[Pub/Sub<br/>2023 replay] --> AT
    DK --> CR[Streamlit on Cloud Run]
    AT --> CR
    SM[Secret Manager<br/>read-only URI] --> CR
```

### Tech stack: each tool has one job

| Stage | Technology | Its job in this project | Why it fits |
|---|---|---|---|
| **Ingest** | ![GCE](https://img.shields.io/badge/-Compute_Engine-4285F4?logo=googlecloud&logoColor=white) | Resumable download of 26.3 GiB from Hugging Face | Cloud Shell was too slow (1.6 MB/s); a VM ran at ~100 MB/s |
| **Store** | ![GCS](https://img.shields.io/badge/-Cloud_Storage-4285F4?logo=googlecloud&logoColor=white) | One bucket, four layers + exports | Cheap, durable, read directly by Spark and DuckDB |
| **Transform** | ![Spark](https://img.shields.io/badge/-Spark_3.5_on_Dataproc-E25A1C?logo=apachespark&logoColor=white) | Dedupe, joins, brand merge, marts over 50M rows | **Scale out, not up**: 26 GiB does not fit a laptop; 3 machines finish in minutes |
| **Analytics** | ![DuckDB](https://img.shields.io/badge/-DuckDB-FFC000?logo=duckdb&logoColor=black) | Queries 01, 02, 03, 06 and the cross-checks | Columnar scans of small Parquet marts in seconds, no server |
| **Documents + search** | ![MongoDB](https://img.shields.io/badge/-MongoDB_Atlas_+_Search-47A248?logo=mongodb&logoColor=white) | Review text, labels, live feed; queries 04, 05, 07 | One review = one document read whole; full-text search over it |
| **AI step** | ![Claude](https://img.shields.io/badge/-Claude_API-D97757?logo=anthropic&logoColor=white) | Labels each complaint with 1 of 7 types | Reads the *reason*, not just keywords; output checked |
| **AI over the database** | ![MCP](https://img.shields.io/badge/-Claude_+_MongoDB_MCP_server-47A248?logo=mongodb&logoColor=white) | Ask the Atlas data questions in plain English; Claude writes and runs the MQL | Read-only server and read-only user; answers match the Spark mart ([demo](docs/mcp_demo.md)) |
| **Streaming** | ![Pub/Sub](https://img.shields.io/badge/-Pub%2FSub-4285F4?logo=googlecloud&logoColor=white) | Replays 2023 reviews into Atlas | At-least-once delivery, no cluster running |
| **Serve** | ![Cloud Run](https://img.shields.io/badge/-Cloud_Run_+_Streamlit-FF4B4B?logo=streamlit&logoColor=white) | Public 9-tab dashboard | Scales to zero; reads GCS directly; Atlas via a read-only secret |
| **Build** | ![GitHub](https://img.shields.io/badge/-GitHub_·_Claude_Code-24292F?logo=github&logoColor=white) | Every change as a reviewed pull request | The agent worked under written rules (see below) |

### Data flow

1. **Ingest:** download 6 JSONL files (26.3 GiB) from Hugging Face on a Compute Engine VM into Cloud Storage (Bronze).
2. **Convert:** Spark reads Bronze with an explicit schema and writes typed Parquet, partitioned by category and year (Silver).
3. **Clean and model:** Spark removes 495,107 duplicate reviews, merges 51 brand spellings and builds a star schema (Gold).
4. **Aggregate:** Spark writes brand × category × year metrics and reviewer metrics (Platinum).
5. **Enrich:** Spark exports the flagged and big brands' reviews; they are loaded into Atlas; Claude labels the complaints.
6. **Analyze:** DuckDB SQL on the marts, MQL and Atlas Search on the documents; every number checked a second way.
7. **Stream:** Pub/Sub replays 2023 reviews into Atlas in half-second batches.
8. **Serve:** the Streamlit dashboard on Cloud Run reads Platinum from GCS and Atlas through a read-only user.

### Performance and cost

| Technique | Effect |
|---|---|
| Parquet **partitioned by category and year** | Jobs and queries read only the partitions they need |
| **Text dropped before the dedupe shuffle** | Only the review length crosses the biggest shuffle |
| **Broadcast** the small product table | No shuffle on the reviews × products join |
| **Explicit schemas** | No inference pass over 50M rows |
| Marts **coalesced** to a few files | Was 1,001 tiny files once |
| **Cluster deleted after every job**; Cloud Run scales to zero | Pay only while something runs |
| Live feed writes in **0.5 s batches** | Median lag fell from 52 s to **4.0 s** |

| Spark job | Layer | Output | Runtime | Checks |
|---|---|---|---|---|
| `to_parquet` | Bronze → Silver | 50,244,263 reviews · 1,939,067 products | ~5 min | row counts = dataset site |
| `eda_traps` | Silver → results | 7 data traps measured | ~2 min | duplicate keys = 495,107 |
| `eda_metrics` | Silver → first marts | first brand × year rates (replaced by `build_gold`) | ~4 min | Beauty 15.2% → 21.3% before dedupe |
| `build_gold` | Silver → Gold → Platinum | 49,749,156 facts · 51 brand merges · marts in 4 files | ~9 min | **21 / 21 PASS** |
| `export_mongo` | Gold → exports | 190,711 flagged + 619,369 big-brand reviews | ~2 min | **4 / 4 PASS** |
| `reviewers` | Gold → Platinum | reviewer tiers · 26,870 burst product-days | ~8 min | **8 / 8 PASS** · Spark 184 = DuckDB 184 |

All jobs ran on Dataproc image 2.2 (Spark 3.5), 1 master + 2 n2-standard-4 workers.

---

## Data sources and challenges

| Source | Size | How it was obtained | Role |
|---|---|---|---|
| [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/), Beauty & Personal Care | 23,911,390 reviews · 1,028,914 products | Hugging Face copy (the UCSD links return 404), resumable download on a VM into GCS | Main category |
| … Health & Household | 25,631,345 reviews · 797,563 products | same | Baseline category |
| … All Beauty | 701,528 reviews · 112,590 products | same | Test set and pipeline check |
| **Total** | **50,244,263 reviews · 1,939,067 products · 26.3 GiB** | | **Bigger than one laptop** |
| Live feed | 7,584 reviews at 50–80 a second | 2023 reviews of the 11 flagged brands, replayed through Pub/Sub | Streaming |

**Data challenges, measured before any analysis** ([`docs/data_traps.md`](docs/data_traps.md)):

| Challenge | Measured | How it was handled |
|---|---|---|
| No review ID | **495,107** rows repeat user + product + time (~1%) | Dedupe in Gold, keep the most-helpful copy |
| Variants look like products | **51.6%** of beauty reviews sit on a color/size variant | Group on `parent_asin` |
| Brand lives in two fields | **69.6%** in `details.Brand`, **27.7%** only in `store`, 2.7% neither | Coalesce, normalize, merge 51 spellings (L'Oréal Paris → L'Oréal, Norelco → Philips) |
| Price mostly missing | **63%** of beauty products | Outcome is share of reviews, not revenue |
| Very short reviews | **10.5%** under 20 characters | Stars only; too short to label |
| Not all verified | **91.1%** verified | Verified-only rate as a robustness check |
| Partial last year; COVID jump | 2023 ends in September; 2020 reviews +37% | Compare 2019 with 2022; 2023 shown as partial |

---

## Exploratory data analysis

Profiled over all 50.2M reviews in Spark (`spark/eda_traps.py`, `spark/reviewers.py`, saved in
[`results/`](results/)), plus a review-length profile of All_Beauty in DuckDB on the Gold table.

**Shape.** 50,244,263 reviews (rating, title, text, user, product, time, helpful votes, verified …) and
1,939,067 products (title, store, price, details …), 2000–2023. Beauty reviews grew 2.5× from 2015 to 2021
and jumped 37% in 2020; 2023 stops in September.

![Rating mix and review length](docs/img/eda_distributions.png)

**Distributions.** Ratings are J-shaped: 65% of Beauty reviews are 5 stars and 17% are 1–2 stars, so a
low-star review is a rare, strong signal and its *share* is what moves. Review length (All_Beauty, 694,252
reviews): median 102 characters, 90th percentile 386, longest 14,989; 10.7% are under 20 characters (Spark
measured ~10.5% in every category: the two engines agree).

![Missing values and outliers](docs/img/eda_missing_outliers.png)

**Missing values.** Price is missing for 63% of beauty products, the brand is only in the `store` field for
27.7% and missing from both for 2.7%; 8.9% of reviews are unverified and 1.0% are duplicate rows. After
joining products, 97.96% of Beauty reviews have a brand and 100% have product info
([`results/data_quality.csv`](results/data_quality.csv)).

**Outliers.** Accounts with 100+ reviews write 3% of reviews, are 80% unverified and give 1–2 stars 6.3% of
the time vs 23.1% for one-time reviewers ([`results/reviewer_tiers.csv`](results/reviewer_tiers.csv)).
26,870 product-days have a sudden burst of 5-star reviews. Helpful votes are extremely skewed: 73% of reviews
have none, the 99.9th percentile is 62 and the maximum is 646.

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

---

## Method and choices

```
rise above category = (brand 2022 − brand 2019) − (category 2022 − category 2019)     [points of 1–2 star share]
```

| Choice | Why |
|---|---|
| Measure each brand **against its category** | The whole category rose 6.0 pts from 2019 to 2022; without this, nearly every brand looks worse |
| **1–2 stars** = a complaint | Clear dissatisfaction; 3 stars is mixed. Claude's labels then say *what* the complaint was |
| Compare **2019 with 2022** | 2019 is the last full pre-COVID year (Beauty reviews 2.6M → 3.5M in 2020, +37%); 2022 is the latest full year. The heat strip covers 2015–2023 to show *when* brands turned |
| **≥ 1,000 reviews** in both years | A brand's low-star share is then accurate to about ±2.5 pts (95%); at 100 reviews ±7.8. The risers moved 9–40 pts |
| → **259 of 122,888 brands** | 104,596 brands (85%) have under 100 reviews in all years; 21,866 were reviewed in both years, 2,392 have ≥ 100 in both, 259 have ≥ 1,000 in both. Those 259 write **28% of 2022 reviews** |
| **11 slipping brands** | The top 10 risers beyond the category, plus TecUnite (+39.9, 998 reviews in 2022, just under the cutoff) |
| **10 big brands** in Atlas | Well-known names across makeup, skin, hair and tools; more did not fit the free 512 MB tier |
| **50 Claude labels** per brand and year | About ±11 pts, so complaint shifts under ~15 pts are treated as noise; ~$2 per 1,000 labels |

---

## Data model: four layers and a star schema

| Layer | Where | What | Check |
|---|---|---|---|
| 🥉 Bronze | `raw/` | 3 review + 3 metadata JSONL files, as delivered, never modified | sizes match Hugging Face; last line of each file is complete JSON |
| 🥈 Silver | `parquet/` | explicit schema, ms → timestamp, partitioned by category/year | All_Beauty 701,528 rows = dataset site |
| 🥇 Gold | `gold/` | star schema, duplicates removed, brand spellings merged | 495,107 removed = measured count; 100% of reviews find a product |
| 💎 Platinum | `marts/`, `results/` | brand × year metrics, category baseline, reviewer tiers | Spark = DuckDB on all 24 All_Beauty years |

| Table | One row = | Notes |
|---|---|---|
| `fact_review` | one review (49,749,156) | key user + product + time; the copy with most helpful votes kept |
| `dim_product` | one product (1,939,067) | `parent_asin`, brand, title, price |
| `brand_alias` | one raw brand spelling | 51 spellings merged into the top 100 brands |
| `dim_brand`, `dim_category`, `dim_date` | brand / category / day | |
| `brand_year_metrics` (mart) | brand × category × year | low-star rate, category rate, share of category reviews |
| `brand_year_reviewers` (mart) | brand × year | power / one-time / repeat reviewer shares, 5-star burst share |

**MongoDB Atlas** (`beauty` database, free M0 tier, ~479 of 512 MB): `reviews` (190,711 reviews of the 11
slipping brands, all years), `famous_reviews` (379,300 reviews of 10 big brands, 2019 and 2022),
`complaint_label` and `famous_complaint_label` (2,100 Claude labels), `live_reviews` and `live_brand_stats`
(the Pub/Sub feed). Search index `review_text` on title and text. Claude can query all of it through the
[MongoDB MCP server](docs/mcp_demo.md). More: [`docs/data_model.md`](docs/data_model.md).

---

## Queries

| # | Question | Engine | Technique | Answer |
|---|---|---|---|---|
| [01](queries/01_ask_twice_all_beauty.sql) | Do DuckDB and Spark agree? | DuckDB | full outer join, aggregation | All 24 years match (694,252 reviews) |
| [02](queries/02_rise_above_category.sql) | Who got worse faster than the category? | DuckDB | self-join 2019 × 2022, category join | TecUnite +39.9, BTYMS +20.1, IMethod +13.4 … |
| [03](queries/03_complaints_vs_share.sql) | Did rising complaints cost share? | DuckDB | `NTILE` / `RANK` windows, correlation | Not in the same period; the year after, ~2× more share lost |
| [04](mongo/q04_complaint_mix.py) | What were the complaints? | MQL + Claude | `$group`, `$lookup` | Formula change, packaging, "doesn't work" by brand |
| [05](mongo/q05_search_phrases.py) | Same answer from every low-star review? | Atlas Search | `$search` compound, phrases | Yes, over 10,325 reviews |
| [06](queries/06_reviewers.sql) | Who writes the reviews? Paid bursts? | Spark + DuckDB | group by reviewer (49.7M), burst window | The rise is real customers, not reviewer mix |
| [07](mongo/q07_sql_vs_mql.py) | Same number in three engines? | MQL + SQL + Spark | pipeline stages vs joins | 11 of 11 brands match to 1e-9 |

Run a SQL query with `.venv/bin/python queries/run.py queries/<file>.sql` and a MongoDB one with
`.venv/bin/python mongo/<file>.py`. More in [`queries/README.md`](queries/README.md).

---

## Findings in detail

Full tables: [`docs/results_so_far.md`](docs/results_so_far.md).

1. **Everything got worse.** Low-star share rose ~6 points in every category, 2019 → 2022.
2. **A few brands got worse much faster.** Beyond the category's rise: TecUnite **+39.9**, BTYMS +20.1,
   IMethod +13.4, EAONE +11.6, CRYSTAL Deodorant and LKE +10.9, Alba Botanica +10.7, HSI +10.4, Viking
   Revolution +10.3, Irish Spring +10.1, Clean & Clear +9.0 (removing duplicates moved every rate by ≤ 0.5 pts).
3. **Three different reasons** (Claude labels on 1,100 low-star reviews, query 04):
   - *"It doesn't work"* for nail and lash brands: TecUnite 38% → 74%, LKE 62% → 94% of low-star reviews.
   - A **formula change** at Irish Spring (4% → 34%, "the recently revised Aloe Mist formula") and Clean & Clear (0% → 18%).
   - A **packaging** problem at Alba Botanica (14% → 46%): spray sunscreens that would not spray.
   - Skin reactions went *down* (9% → 5%).
4. **Search agrees** (query 05): over all 10,325 low-star reviews, "new formula" mentions at Irish Spring rose
   1.5 → 10.4 per 100 and sprayer complaints at Alba Botanica 5.5 → 31.2 per 100.
5. **When they turned** (2015–2023): WAHL has been worse than its category every year since 2015; NYX turned
   in 2020; Irish Spring was 10 points *better* than its category in 2021 and worse in 2022, the year of the formula change.
6. **Big brands mostly move with the category.** NIVEA is the best big brand (−6.0 vs the category in 2022),
   WAHL the worst (+10.8). Their complaints lean to smell/texture (25% vs 13%) and irritation (11% vs 7%).
7. **It matters, a year later** (query 03, 259 brands): in the same period, complaint rise and share change are
   unrelated (corr −0.006). The year after, the brands whose complaints rose most lost **about twice as much
   share** (−20% vs −10%; corr −0.17, p < 0.01). Real but small.
8. **The rise is real customers** (query 06). Every one of the 11 slipping brands rose as much or more without
   power reviewers (TecUnite +45.9 → +47.7). 5-star bursts mostly disappeared (27 brands over 1% in 2019, 7 in 2022)
   and do not predict slipping.
9. **Live:** replaying 7,584 reviews from 2023 through Pub/Sub, TecUnite kept getting worse (69.6% low-star vs 63.4% in 2022).

**Conclusions for a buyer:** judge a brand against its category, not against last year; treat a rising
complaint rate as an early warning (it comes about a year before share loss); let the reason decide the
response (a formula change or broken sprayer is fixable, "it doesn't work" is product quality); and expect
big names to track the category, with exceptions to watch (WAHL, NYX) and some that beat it (NIVEA, Dove, CeraVe).

---

## Checks: every number twice

| What | First engine | Second engine / known count | Result |
|---|---|---|---|
| Raw row counts | Spark | dataset site (All_Beauty 701,528) | ✅ match |
| Duplicates removed | Spark | measured earlier with a different method | ✅ 495,107 |
| Yearly counts and rates, All_Beauty | Spark | DuckDB, raw and deduped (query 01) | ✅ 24 / 24 years |
| Share of category reviews | Spark mart | Spark SQL on the Gold tables | ✅ top 5 brands, 1e-12 |
| Query 03 medians and correlations | DuckDB | plain Python | ✅ match |
| Brand × year counts in Atlas | MQL | DuckDB on the Spark mart | ✅ 160 brand-years |
| Query 02 headline, 11 brands | MQL | SQL and Spark (query 07) | ✅ 11 / 11, 1e-9 |
| Complaint-phrase counts | Atlas Search | DuckDB regex on the same file | ✅ +6% / −1.5% |
| Reviews under 20 characters | Spark (all categories) | DuckDB (All_Beauty Gold) | ✅ ~10.5% vs 10.7% |
| 5-star burst reviews, All_Beauty | Spark | DuckDB | ✅ 184 = 184 |
| Live feed counters | MQL | DuckDB on the export | ✅ 7,584 |
| TecUnite 2022 low-star share | MongoDB MCP server (aggregate tool) | Spark mart | ✅ 998 reviews, 63.4% = 63.4% |
| Claude complaint labels | Claude | blind hand labels (`mongo/hand_check.py`) | ⏳ in progress |

The checks caught five real bugs, written up in [`docs/PROGRESS.md`](docs/PROGRESS.md): the Atlas Search
English analyzer dropping stop words ("not the same" matched every "same"), a download tool silently leaving
85,688 of 701,528 rows, old local files counted twice after a rerun, tied rows ordered differently on GCS
than locally, and the Atlas free tier blocking all writes at 512 MB.

---

## Dashboard

**Live:** [beauty-complaint-radar-909556074519.us-central1.run.app](https://beauty-complaint-radar-909556074519.us-central1.run.app)
(Cloud Run; the first load after idle takes ~10 s)

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/dashboard_years.png" alt="Through the years: heat strip"/><br/><b>Through the years</b>: the heat strip shows when each brand turned</td>
<td width="50%" valign="top"><img src="docs/img/dashboard_complaints.png" alt="Complaint map"/><br/><b>Complaint map</b>: Claude's labels by brand, checked with Atlas Search</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/img/dashboard_deepdive.png" alt="Brand deep-dive: Irish Spring"/><br/><b>Brand deep-dive</b>: when it broke, why, customer quotes, live phrase search</td>
<td width="50%" valign="top"><img src="docs/img/dashboard_live.png" alt="Live feed"/><br/><b>Live feed</b>: 2023 reviews arriving through Pub/Sub, refreshed every 2 s</td>
</tr>
</table>

| Tab | What it shows |
|---|---|
| **Overview** | Categories over time, the fastest risers, leaderboards, and "how we chose" |
| **Big brands** | Top 20 report card: points vs the category, grade, trend |
| **Through the years** | Heat strip 2015–2023 with turning points |
| **Brand deep-dive** | When it broke, complaint mix, customer quotes, Atlas Search box |
| **Complaint map** | Brands × complaint types, plus the Atlas Search check |
| **Did it matter?** | 259-brand scatter, quartile bars, reviewer tiers and the rise without power reviewers |
| **Live feed** | The Pub/Sub replay, refreshing every 2 seconds |
| **Face-off** · **Guess the brand** | Compare two brands; a quiz on complaint quotes |

**How it runs:** built from the [`Dockerfile`](Dockerfile) with Cloud Build and deployed to Cloud Run by
[`infra/deploy_dashboard.sh`](infra/deploy_dashboard.sh); scales to zero when idle. DuckDB reads the Platinum
files **directly from GCS** (`DATA_ROOT=gs://…`), so the same queries run locally and in the cloud. Atlas is
reached as a **read-only user** whose URI lives in Secret Manager. Colors are color-blind safe; every chart has
a table view.

---

## Getting started

### Prerequisites

```
Python 3.13 · Google Cloud SDK (gcloud) · a GCP project on free-trial credits
MongoDB Atlas cluster (free M0) · Anthropic API access (for the labeling step only)
```

Put the Atlas URI in a local `.env` as `MONGODB_URI` (never committed), set the project and bucket in
[`infra/config.sh`](infra/config.sh), and log in with `gcloud auth login`.

### Installation

```bash
git clone https://github.com/BesteKarnibat/beauty-brand-complaint-trends.git
cd beauty-brand-complaint-trends
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
source infra/config.sh
bash infra/01_setup_gcp.sh                       # once: APIs, bucket, IAM
```

### Run the pipeline

```bash
# 1. Ingest (Bronze): run infra/02_download_to_gcs.sh on a VM (see the comments in the file)

# 2. Build the lake on Dataproc
bash infra/cluster_create.sh                     # ~2 min; deletes itself after 1 h idle
bash infra/submit.sh spark/to_parquet.py         # Bronze -> Silver            (~5 min)
bash infra/submit.sh spark/build_gold.py         # Silver -> Gold -> Platinum  (~9 min)
bash infra/submit.sh spark/reviewers.py          # reviewer marts              (~8 min)
bash infra/submit.sh spark/export_mongo.py       # 11 slipping brands for Atlas
bash infra/submit.sh spark/export_mongo.py famous  # big brands for Atlas
bash infra/cluster_delete.sh                     # always; confirms 0 clusters, 0 VMs

# 3. Query with DuckDB
bash infra/fetch_local.sh                        # marts + results + checks -> local/
.venv/bin/python queries/run.py queries/02_rise_above_category.sql

# 4. Atlas, Claude and Atlas Search
.venv/bin/python mongo/load_reviews.py                     # -> beauty.reviews
.venv/bin/python mongo/load_reviews.py --group famous      # -> beauty.famous_reviews
.venv/bin/python mongo/label_complaints.py --test 10       # then --run, then --collect (~$2)
.venv/bin/python mongo/q04_complaint_mix.py
.venv/bin/python mongo/q07_sql_vs_mql.py                   # ask it twice: MQL = SQL = Spark

# 5. Live feed (two terminals)
bash infra/pubsub_create.sh
.venv/bin/python mongo/stream_subscribe.py --reset
.venv/bin/python mongo/stream_publish.py --rate 50
bash infra/pubsub_delete.sh

# 6. Ask Claude over the MongoDB MCP server (Claude Desktop; see docs/mcp_demo.md)
bash mongo/mcp_server.sh --dryRun                           # check the settings; Claude Desktop starts it itself

# 7. Serve
.venv/bin/streamlit run dashboard/app.py                   # local
bash infra/dashboard_secret.sh                             # read-only Atlas URI -> Secret Manager
bash infra/deploy_dashboard.sh                             # -> Cloud Run, prints the public URL
```

**Cost:** Dataproc only while a job runs (each cluster deleted afterwards), Atlas on the free tier, Pub/Sub
and Cloud Run inside their free tiers, and about **$4.20** of Claude API calls in total.

---

## Project structure

```
beauty-brand-complaint-trends/
│
├── README.md                        # You are here
├── Final_Project_Presentation.pdf   # The slide deck: problem, data, EDA, architecture, findings
├── CLAUDE.md                        # Rules the AI coding agent reads first
├── .claude/skills/                  # Step-by-step procedures for the agent
│   ├── spark-dataproc-job/          #   create → submit → verify → delete a Spark job
│   └── review-complaint-labeling/   #   the 7 labels, sampling, privacy, hand check
├── requirements.txt · Dockerfile
│
├── infra/                           # Google Cloud: setup, download, Dataproc, Pub/Sub, Cloud Run
│   ├── config.sh                    #   project, region, bucket (source it first)
│   ├── 01_setup_gcp.sh · 02_download_to_gcs.sh
│   ├── cluster_create.sh · submit.sh · cluster_delete.sh
│   ├── fetch_local.sh               #   copies marts and results for DuckDB
│   ├── pubsub_create.sh · pubsub_delete.sh
│   └── dashboard_secret.sh · deploy_dashboard.sh
│
├── spark/                           # Spark jobs on Dataproc
│   ├── to_parquet.py                #   Bronze → Silver
│   ├── eda_traps.py · eda_metrics.py  # data traps, first metrics
│   ├── build_gold.py                #   Silver → Gold (star schema) → Platinum (marts)
│   ├── reviewers.py                 #   reviewer tiers, 5-star bursts
│   └── export_mongo.py              #   review documents for Atlas
│
├── queries/                         # DuckDB SQL
│   ├── 01_ask_twice_all_beauty.sql · 02_rise_above_category.sql
│   ├── 03_complaints_vs_share.sql · 06_reviewers.sql
│   ├── check_dedupe_all_beauty.sql · check_reviewers_all_beauty.sql
│   └── run.py                       #   runner
│
├── mongo/                           # MongoDB Atlas, Claude, Atlas Search, live feed
│   ├── load_reviews.py · label_complaints.py · hand_check.py
│   ├── q04_complaint_mix.py · q05_search_phrases.py · q07_sql_vs_mql.py
│   ├── mcp_server.sh                #   starts the MongoDB MCP server for Claude, read-only
│   └── stream_publish.py · stream_subscribe.py
│
├── dashboard/app.py                 # Beauty Complaint Radar (Streamlit, 9 tabs)
├── results/                         # Small aggregate CSVs and job checks (no review data)
└── docs/                            # Progress log, data model, data traps, findings, figures (img/)
```

No review data, keys or connection strings are in the repo: data stays in GCS and the git-ignored `local/`,
secrets in `.env` and Secret Manager.

---

## How the AI agent was controlled

Claude Code worked in this repo as a pair programmer: it wrote and ran the Spark jobs, the queries, the
MongoDB and Pub/Sub scripts and the dashboard, under rules I set and reviewed.

- **[`CLAUDE.md`](CLAUDE.md)**, the rules it reads first: never touch `raw/`; never commit data or secrets;
  **ask before creating anything that costs money**; show the diff before running a job and the output after;
  explain what crosses the Spark shuffle; always delete the Dataproc cluster and confirm; give every new
  number a second-engine check.
- **[`.claude/skills/`](.claude/skills/)**, procedures it must follow: `spark-dataproc-job` and
  `review-complaint-labeling` (only title and text go to the model).
- **The Claude API** labels complaints: `claude-opus-5-5` at low effort with a JSON schema, sent as Message
  Batches at half price, tested on 10 reviews and approved before each paid run.
- **I approved every cost** and merged every pull request; the checks caught several of the agent's own mistakes.

---

## Skills demonstrated

**Data engineering**
- Distributed processing on Spark (Dataproc): 50M-row dedupe, joins and window functions
- Medallion lake design (Bronze → Silver → Gold → Platinum) and star-schema modeling
- Explicit schemas, partitioning, broadcast joins, shuffle-aware design
- Streaming ingestion with Pub/Sub and batched, idempotent writes
- Cloud deployment: Cloud Run, Cloud Build, Secret Manager, IAM, cost control

**Databases and queries**
- Analytical SQL in DuckDB: self-joins, window functions (`NTILE`, `RANK`), correlations
- MongoDB aggregation pipelines (`$group`, `$lookup`) and Atlas Search (`$search`)
- Cross-engine validation: the same number in MQL, SQL and Spark

**AI and analysis**
- LLM classification with JSON-schema output and batch processing, checked against search and hand labels
- EDA at scale: distributions, missing values, outliers, and the design decisions they drove
- Statistical reasoning: sampling error, category baselines, lead/lag correlation

**Communication**
- A public dashboard, a slide deck and a written progress log of what broke and how it was fixed

---

## Use cases

- **Retail buyers and distributors:** which brands to cut, renegotiate or watch, a year early
- **Brand managers:** catch a formula or packaging problem from complaints before sales drop
- **Category managers:** separate category-wide decline from brand-specific decline
- **Marketplace trust teams:** check whether ratings come from real buyers or review bursts
- **Other categories:** the same pipeline fits any review-driven category (electronics, grocery, toys) by changing the input files

---

## Limitations and future work

- **Reviews stand in for sales.** "Share of reviews" is a proxy; Amazon sales data is not public.
- **2023 is partial** (the data ends in September), so 2019 and 2022 are the headline years.
- **Atlas holds 21 brands** because the free tier is 512 MB; the 10 big brands are loaded for 2019 and 2022 only.
- **Claude labels are a sample** (50 per brand-year; one review = 2 points). A blind hand check is in progress.
- **Future work:** validate complaints against FDA cosmetic adverse-event reports; process the live feed with
  Spark Structured Streaming; add price tiers once price
  coverage improves.

---

## Data sources, license and acknowledgments

- **[Amazon Reviews 2023](https://amazon-reviews-2023.github.io/)**, McAuley Lab, UC San Diego, via
  [Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023). Released for research; the lab
  assigns no formal license. Used here for non-commercial coursework; no review data is stored in this repo.
- Cite: Hou et al., 2024, *Bridging Language and Items for Retrieval and Recommendation*.
- Thanks to the ADSP 32030 teaching team for the course and the feedback at the check-in.

---

<div align="center">

If you found this project useful or interesting, please consider giving it a ⭐

</div>
