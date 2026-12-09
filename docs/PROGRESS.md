# Progress log

What has been done so far, what went wrong and how it was fixed, and what is next.
Last updated: November 26, 2026.

## Status at a glance

| Piece | Status |
|---|---|
| Bronze: raw JSONL in GCS (26.3 GiB) | ✅ Done |
| Silver: typed Parquet, partitioned by category/year | ✅ Done (dedupe happens in Gold) |
| Gold: star schema tables saved | ✅ Done (`gold/`, Nov 26) |
| Platinum: brand_year_metrics, category_year | ✅ Rebuilt on deduped data, 4 files |
| DuckDB checks ("ask it twice") | ✅ Done, incl. dedupe (24/24 years) |
| brand_alias / dim_brand | ✅ Top 100, 51 merges; L'Oréal Professionnel split out, Norelco → Philips |
| MongoDB Atlas + Atlas Search | ✅ Loaded 190,711 reviews (11 brands), search index ready |
| Claude complaint labeling | ✅ 1,100 labeled ($2.15); hand check pending |
| Outcome: share of reviews vs complaints | ✅ Query 03: risers lose ~2x share the next year |
| Reviewer / graph analysis | ✅ `spark/reviewers.py` + query 06 (Finding 9) |
| Live or incremental piece | 💡 Stretch |
| Dashboard | ✅ `dashboard/app.py` (Streamlit, 9 tabs, game) |
| Recording, repo walkthrough | ⏳ Final week |

## Grades so far

- Proposal: 9/10. Missing: name, "how" paragraph, three tools, two placeholders (size, license).
- Check-in: 10/10 + 5 extra credit for presenting in class (15/15).

## Timeline

### Nov 15–16: data in, first results, check-in deck

1. **Download.** The UCSD links on the dataset site return 404. Switched to the
   Hugging Face copy (`McAuley-Lab/Amazon-Reviews-2023`, plain `.jsonl`).
2. **Cloud Shell was too slow** (1.6 MB/s) and the stream dropped (curl error 92,
   HTTP/2). Moved to a VM (`e2-standard-2`, 100 GB disk): ~100 MB/s, download to
   disk with `--http1.1 -C -` (resume), then upload. VM deleted after.
3. **IAM.** The VM and Dataproc run as the compute service account, which had no
   access. Fixed by granting `roles/storage.objectAdmin` on the bucket and
   `roles/dataproc.worker` on the project (from Cloud Shell, as the owner;
   the service account cannot grant itself roles).
4. **Bronze landed:** 3 review files (21.18 GiB) + 3 metadata files (5.14 GiB).
5. **`spark/to_parquet.py`** (~5 min): 50,244,263 reviews, 1,939,067 products.
   All_Beauty = 701,528 rows, matching the 701.5K on the dataset site.
6. **`spark/eda_metrics.py`** (~4 min): brand mart and result tables.
7. **DuckDB check:** All_Beauty per-year counts and rates match Spark on all 24 years.
8. **`spark/eda_traps.py`** (~2 min): measured seven data traps (see `data_traps.md`).
9. **Check-in deck:** `docs/checkin/Checkin_BesteKarnibat.pptx` (15 slides).

### Nov 17: check-in presented in class

Feedback from Prof. Barry, things to consider:
- Revenue and outcomes: did brands with rising complaints lose share?
- Graph angle: who drives the reviews? Dominant reviewers, possibly paid reviews.
- FDA adverse events as a second source to validate against.
- Save the Gold tables, add brand_alias, get Atlas + Claude labeling running.
- Something live or incremental.

### Nov 25–26: Gold tables saved (`spark/build_gold.py`, ~9 min)

1. **Logged in from the laptop** (`gcloud auth login`, then the scripts in `infra/` now pass
   `--project`, because the laptop's default project was a different one).
2. **Dedupe** on (user_id, parent_asin, timestamp), keeping the copy with the most helpful
   votes: 50,244,263 → 49,749,156 rows. Removed exactly the 495,107 measured earlier
   (7,276 / 242,535 / 245,296). Only 4 duplicate keys had copies with different ratings,
   so the copies are almost all exact repeats.
3. **Gold saved** under `gold/`: fact_review (no text, `text_len` only), dim_product,
   brand_alias, dim_brand, dim_category, dim_date.
4. **brand_alias**: top 100 beauty brands; a manual map plus "top brand + known ending"
   (paris, men, professional, cosmetics...). 44 spellings merged, e.g. L'Oréal Paris
   (273,250 reviews) → loreal, Maybelline New York → maybelline, Nivea Men → nivea,
   Wahl Professional → wahl. L'Oréal Professionnel (salon line, 1,757 reviews) kept as
   its own brand after a hand check; rerun took L'Oréal from 275,505 to 273,748 reviews.
   List in `results/brand_alias_merges/`.
5. **Platinum rebuilt**: brand_year_metrics is now 4 files (was 1,001), with
   `share_of_category_reviews`, a verified-only low-star rate and the gap to the category.
6. **Effect of dedupe** is small: Beauty low-star 2019 0.15228 → 0.15215,
   2022 0.21277 → 0.21243; TecUnite 2019 17.3% → 17.5%, 2022 63.4% unchanged.
7. **Checks**: all 21 passed (`results/gold_checks/`), including share of category
   = Spark SQL on the Gold tables for the top 5 brands. Cluster deleted, 0 clusters, 0 VMs.

## What the final (Dec 11) must have

- A running system, end to end, in the cloud, using at least three course platforms.
- Big data (more than one computer can handle) or live/streaming through Spark.
- At least 5 meaty queries in the repo; show some with results in the recording.
- Findings and conclusions that close the loop on the problem.
- Story order: problem → how → data sources → architecture → layers and model →
  analysis → conclusions → demo. About 10 minutes, under 15.
- Agent instructions in the repo (`CLAUDE.md`, `.claude/skills/`).
- GitHub repo (public), the recording, and a zip of the materials. End with a repo walkthrough.

## Next steps (in order)

### Week of Nov 25 (Thanksgiving, light)
- [x] Spark job `spark/build_gold.py` (Nov 26):
  - dropDuplicates on (user_id, parent_asin, timestamp) in Silver
  - brand_alias for the top 100 beauty brands (e.g. L'Oréal Paris → L'Oréal)
  - save Gold tables: fact_review, dim_product, dim_brand, dim_category, dim_date
  - rebuild Platinum with `.coalesce()` (fix the 1,001 small files)
  - add share of category reviews per brand-year (outcome proxy)
- [ ] Finish the hand check of `results/brand_alias_merges/` (L'Oréal Professionnel done; Philips Norelco still separate).
- [x] DuckDB check of the deduped All_Beauty counts (Nov 26, `queries/check_dedupe_all_beauty.sql`):
      DuckDB dedupes on its own and matches Spark on all 24 years; 694,252 rows in both.
- [x] Rerun query 02 on the clean data (Nov 26): same brands, rates within 0.5 pts; TecUnite
      drops out only because 2022 fell to 998 reviews (cutoff 1,000). See `results_so_far.md`.
- [x] `infra/fetch_local.sh` hung on the All_Beauty copy: gcloud 567 crashes (TypeError) on sliced
      downloads of the 7 bigger files and then hangs, leaving a partial copy (85,688 of 701,528 rows).
      Fixed by turning sliced/parallel downloads off in the script.
- [x] Query 01 now reads the clean Gold `fact_review` (Nov 27): all 24 All_Beauty years match Spark,
      694,252 reviews in both. `fetch_local.sh` also copies Gold All_Beauty to `local/gold/`.
- [x] Rerun `build_gold.py` with Norelco merged into Philips (Nov 27, 9.0 min, 21/21 checks):
      Philips 193,292 → 253,272 reviews (+59,980 from 7 Norelco spellings); 51 spellings merged.
      Query 02 unchanged. Philips Sonicare (29,861 reviews) stays separate for now.
- [x] `fetch_local.sh` kept old local files after each rerun (Spark writes new file names), so
      DuckDB counted two runs at once. It now mirrors GCS and deletes files gone from the bucket.
- [x] Query 03: complaints vs share of reviews (Nov 27). No link in the same window; one year
      later the biggest complaint risers lost ~2x more share (corr -0.17, p < 0.01). Small effect.
      See Finding 4 in `results_so_far.md`.

### Week of Dec 1
- [x] MongoDB Atlas (Dec 8): all 190,711 reviews of 11 flagged brands (top 10 risers from query 02
      + TecUnite) in `beauty.reviews`. `spark/export_mongo.py` (2.3 min) exports them with text;
      `mongo/load_reviews.py` (3.3 min) loads them. 65 MB on disk, fits the free tier, so no sampling.
      Checks: 190,711 everywhere; MQL brand x year counts = DuckDB mart on all 140 brand-years.
      Note: gcloud login expires after ~a week; rerun `gcloud auth login` when Dataproc says reauth.
- [x] Atlas Search index `review_text` (title + text, English analyzer; brand/year/rating filters): READY.
- [x] Query 05 on Atlas Search (Dec 8): `mongo/q05_search_phrases.py`, all 10,325 low-star reviews
      of 2019/2022. Confirms query 04 (formula: Irish Spring, Clean & Clear, CRYSTAL; Alba sprayer).
      Checked against DuckDB regex (+6%, -1.5%). Avoid stop-word phrases ("not the same").
- [x] Claude labeling (Dec 8): 1,100 low-star reviews (50 per brand x {2019, 2022}) in
      `beauty.complaint_label`; Opus 5.5, effort low, one batch, 0 failures, $2.15.
- [x] **Well-known brands in Atlas (Dec 8):** `spark/export_mongo.py famous` exports the 20 most-reviewed
      brands of 2022, 2019 and 2022 only (619,369 reviews, 2.1 min, 4/4 checks). All 20 did not fit: the load hit
      the M0 free tier's 512 MB quota at 475K reviews (Atlas counts uncompressed data + indexes, not disk
      size) and blocked all writes until the partial collection was dropped. Now `load_reviews.py --group
      famous` keeps 10 brands in full (L'Oreal, Maybelline, NYX, Revlon, Neutrogena, Dove, e.l.f., CeraVe,
      NIVEA, WAHL): 379,300 reviews in `beauty.famous_reviews`, counts = mart on all 20 brand-years, and a
      guard stops inserting above 495 MB. Cluster now at 479 MB of 512: no room for more brands.
- [x] Claude labels for the 10 famous brands: 1,000 low-star reviews (50 per brand x 2019/2022) in
      `beauty.famous_complaint_label`, ~$2.09 (`label_complaints.py --group famous`).
- [ ] Hand-check 150 labels: `mongo/hand_check.py --export` wrote `local/labels/hand_check.csv`.
- [x] Query 04 (complaint mix): `mongo/q04_complaint_mix.py`. See Finding 5.
- [x] Query 07 (Dec 8): `mongo/q07_sql_vs_mql.py`, query 02's headline for the 11 brands in MQL, SQL
      (DuckDB on the export) and Spark's mart: 11 of 11 match to 1e-9.
- [x] Reviewer analysis in Spark (Dec 8): `spark/reviewers.py` (8.0 min, 8/8 checks) writes
      `marts/brand_year_reviewers` and `results/reviewer_tiers`; `queries/06_reviewers.sql`. Power reviewers
      (100+) are 80% unverified with 6% low-star; 5-star bursts fell (27 -> 7 brands over 1%); the 11
      slipping brands rose as much or more without power reviewers. See Finding 9.

### Week of Dec 7
- [x] Streamlit dashboard "Beauty Complaint Radar" (Dec 8): `.venv/bin/streamlit run dashboard/app.py`.
      Eight tabs, 14 charts. Added for well-known brands (from the Spark mart, any brand): **leaderboards**
      on the Overview (glow-ups: Kopari -15.6, Clairol, No7; fan favorites: O'Keeffe's 8.9%, Boldify, AVON;
      watch list), **Big brands** (top 20 by 2022 reviews graded A-F vs the category, e.g. NIVEA A -6.0,
      WAHL F +10.8; L'Oreal +2.9 just tracks the category), **Face-off** (pick 2-3 brands: report cards,
      crown, trend lines) and **Guess the brand** (a real review with the brand hidden; score + streak).
      **Through the years** (heat strip of every brand's gap to the category, 2015-2023, with turning
      points; year-over-year bars for any brand; years under 500 reviews faded). See Finding 8.
      Original five: **Overview** (3 categories over time; slope chart of the top risers vs the
      category) · **Brand deep-dive** (scorecard; monthly trend with the lasting break, e.g. Irish Spring
      Apr 2022 +12 pts; star mix 2019 vs 2022; Claude complaint mix; evidence quotes; Atlas Search) ·
      **Why** (complaint heatmap 11 brands x 7 types; all-brand mix; Atlas Search themes) · **Did it
      matter** (scatter of 259 brands, complaint rise vs next-year share change, with fit; quarter bars)
      · **Live** (Pub/Sub feed: progress, 2023 vs 2022 dumbbell, latest reviews; refreshes every 2 s).
      Palettes run through the dataviz validator (3 lines all-pairs; blue/red diverging); direct
      labels and a table view where contrast is under 3:1.
- [x] **Pub/Sub live feed (Dec 8), design B: Pub/Sub -> Atlas.** `mongo/stream_publish.py` replays
      the 11 brands' 7,584 reviews from 2023 in time order to topic `reviews-live`;
      `mongo/stream_subscribe.py` writes each to `beauty.live_reviews` and updates
      `beauty.live_brand_stats` (running 2023 low-star rate next to 2022). Redeliveries are
      ignored by _id. Full replay (7,584 at 50/s, 152 s): 7,584/7,584 in Atlas, lag median 4.0 s
      (95th pct 11.7 s), 3/3 checks (count, MQL, DuckDB). First version wrote one message at a time,
      managed ~25/s and fell ~50 s behind; it now writes and acks in half-second batches.
      Live 2023 vs 2022: TecUnite 69.6% vs 63.4% (still worse); most others eased (BTYMS 28.2% vs 38.2%).
      `infra/pubsub_create.sh` / `pubsub_delete.sh`.
      Auth: uses the `gcloud` login token (`mongo/gcp_auth.py`); this Mac's ADC lacks rights.
- [ ] Replay again during the recording (subscriber first, then publisher), then `infra/pubsub_delete.sh`.
- [x] README write-up (Dec 8): problem → how → data → architecture → layers → queries → findings →
      conclusions → checks → dashboard → how to run → AI agents → limitations. `results/` refreshed with the
      clean CSVs and a `results/README.md`; `docs/data_model.md` statuses updated.
- [x] **Dashboard on Cloud Run (Dec 9):** https://beauty-complaint-radar-909556074519.us-central1.run.app
      `Dockerfile` + `infra/deploy_dashboard.sh` (Cloud Build, scales to zero). DuckDB reads Platinum straight
      from GCS via gcsfs (`DATA_ROOT`); results identical to the local copies (queries 02 and 03). Atlas via
      read-only user `dashboard_ro` (URI in Secret Manager `mongodb-uri-ro`); Atlas Network Access opened to
      0.0.0.0/0 because Cloud Run has no fixed IP. Issues: Cloud Build needed `roles/cloudbuild.builds.builder`
      on the compute service account (granted by the owner); Atlas refused the TLS handshake until the IP
      list was opened; query 02 had tied rows in a different order on GCS, so it now breaks ties by brand.
- [x] **Dashboard review and redesign (Dec 9):** tabs in story order without emoji; one filter
      bar (brand group + brand), shown only on Through the years, Brand deep-dive and Complaint map and kept in
      sync (first a sidebar, moved after feedback); title clears Streamlit's toolbar; compact hero on the
      Overview only; KPI cards with sans-serif numbers and a context line each ("259 brands with enough data"
      replaces the vanity "123K brands"); neutral page with blue-tinted accents; shorter insights; a loading
      message for cold starts. Cut: year-over-year bars, star-mix chart, "all brands together". Merged the Big
      brands cards and bars into one report-card chart. Added Finding 9 (who writes the reviews) to Did it matter?
- [x] Made every analysis choice explicit (Dec 9): dashboard Overview "How we chose" (brand funnel 122,888 →
      21,866 → 2,392 → 259; the 259 write 28% of 2022 reviews) and a decisions table with the reason and number
      for each choice (category baseline, 1–2 stars, 2019 vs 2022, ≥ 1,000 reviews = ±2.5 pts, 11 + 10 brands,
      50 labels = ±11 pts, cleaning). Same table in the README. KPI now reads "259 of 123K".
- [ ] Hand-check the 150 labels (`local/labels/hand_check.csv`), then `mongo/hand_check.py --score`.
- [ ] Record the video (10–15 min, end with a repo walkthrough), zip the materials, submit early.
      After recording the live feed: `bash infra/pubsub_delete.sh`.
