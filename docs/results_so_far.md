# Results so far

Findings 1–3 were first measured **before deduplication**; the rerun on the clean data moved every
rate by 0.5 points or less (see "After dedupe" under Finding 2). Findings 4–9 use the clean data.
The README has the final, clean numbers.

## Data size

| Category | Reviews | Products | Raw size (reviews + meta) |
|---|---|---|---|
| Beauty_and_Personal_Care | 23,911,390 | 1,028,914 | 11.0 GB + 2.8 GB |
| Health_and_Household | 25,631,345 | 797,563 | 11.4 GB + 2.5 GB |
| All_Beauty | 701,528 | 112,590 | 0.33 GB + 0.21 GB |
| **Total** | **50,244,263** | **1,939,067** | **26.3 GiB** |

## Finding 1: low-star reviews rose about 6 points everywhere

Share of 1–2 star reviews, 2019 → 2022:

| Category | 2019 | 2022 | Change |
|---|---|---|---|
| Beauty_and_Personal_Care | 15.2% | 21.3% | +6.05 pts |
| Health_and_Household | 13.5% | 19.8% | +6.3 pts |
| All_Beauty | 19.3% | 25.8% | +6.5 pts |

So a brand only has a real problem if it rose **faster than its category**.

## Finding 2: brands that got worse faster than their category (2019 → 2022)

Beauty_and_Personal_Care, brands with ≥ 1,000 reviews in both years (`queries/02_rise_above_category.sql`):

| Brand | 2019 | 2022 | Rise beyond category (pts) |
|---|---|---|---|
| TecUnite | 17.3% | 63.4% | +40.0 (outlier, check product mix) |
| BTYMS | 12.1% | 38.6% | +20.4 |
| iMethod | 19.4% | 38.8% | +13.3 |
| EAONE | 12.5% | 30.2% | +11.7 |
| LKE | 14.8% | 31.8% | +11.0 |
| CRYSTAL Deodorant | 18.1% | 35.0% | +10.9 |
| HSI PROFESSIONAL | 13.5% | 30.4% | +10.8 |
| Alba Botanica | 19.9% | 36.7% | +10.7 |
| Viking Revolution | 6.3% | 22.5% | +10.2 |
| Irish Spring | 6.5% | 22.8% | +10.2 |
| Clean & Clear | 11.8% | 27.2% | +9.3 |
| Got2B | 12.7% | 27.5% | +8.7 |
| Sky Organics | 10.6% | 25.3% | +8.6 |
| Mitchum | 15.0% | 29.6% | +8.5 |
| Haus Laboratories | 10.8% | 25.2% | +8.3 |

Pattern to explain: deodorant and body-care brands keep showing up.

### After dedupe (Nov 26, `build_gold.py` + query 02 rerun)

Removing duplicates moved every rate by 0.5 points or less, and 14 of the 15 brands are the same.
- **BTYMS** is now #1 at +20.1 (12.0% → 38.2%), followed by iMethod +13.4, EAONE +11.6,
  CRYSTAL Deodorant +10.9, LKE +10.9.
- **TecUnite** leaves the table only because its 2022 count fell from just over 1,000 to 998,
  under the 1,000-review cutoff. Its rate is unchanged (17.5% → 63.4%, +39.9).
  We keep the 1,000 cutoff and footnote TecUnite in the deck and the dashboard.
- **Mitchum** (+8.0) is tied with Gold Bond just outside the top 15. **BeautifyBeauties** (+8.3)
  and **Gold Bond** (+8.0) are new in it.
- The category rose 6.03 points (15.215% → 21.243%), was 6.05.


## Finding 4: rising complaints come before losing share, not with it

Query 03 (`queries/03_complaints_vs_share.sql`), 259 Beauty_and_Personal_Care brands with
≥ 1,000 reviews in 2019 and 2022. Share = the brand's share of all category reviews.

| Complaint rise 2019→2022 (vs category) | Brands | Median share change 2019→2022 | Median share change 2022→2023 | Lost share 2022→2023 |
|---|---|---|---|---|
| Lowest quarter (−15.6 to −2.1 pts) | 65 | −24.5% | −10.8% | 71% |
| 2nd (−2.0 to +0.4) | 65 | −29.5% | −9.1% | 69% |
| 3rd (+0.4 to +2.7) | 65 | −23.9% | −22.5% | 86% |
| Highest quarter (+2.8 to +20.1) | 64 | −29.9% | −20.1% | 75% |

- **Same window: no link** (correlation −0.006). Every group lost about a quarter of its share,
  because small new brands took a growing slice of the category.
- **One year later: yes.** Brands whose complaints rose most lost about **twice as much share**
  in 2023. Correlation −0.174 (rank −0.171), t = −2.84, p < 0.01.
- **Small effect:** complaint rise explains about 3% of the variation in share change. Complaints
  are one signal among many, not the main driver.
- 13 of the 15 top risers from Finding 2 lost share in 2023 (exceptions: LKE +14.2%, Viking Revolution +23.2%).
- Caveats: reviews stand in for sales; 2023 ends in September, so seasonal brands can be off.
- Check: the same medians and correlations recomputed in plain Python from the raw mart rows.

## Finding 5: what the complaints were about (Claude labels, query 04)

1,100 low-star reviews labeled by Claude (50 per brand for 2019 and for 2022, 11 flagged brands;
`mongo/q04_complaint_mix.py`). Shares are of low-star reviews; with 50 per brand-year, one
review = 2 points, so treat differences under ~15 points as noise.

| Brand | What rose, 2019 → 2022 |
|---|---|
| Irish Spring | **formula change** 4% → 34% ("the recently revised Aloe Mist formula") |
| Alba Botanica | **packaging / leaks** 14% → 46% |
| BTYMS, LKE, TecUnite | **not effective** 42% → 76%, 62% → 94%, 38% → 74% (nail and lash-tape products) |
| Clean & Clear | **fake / wrong item** 10% → 32%; irritation fell 48% → 18% |

- All 11 brands together: not effective 37% → 42%, formula change 1% → 7%, irritation 9% → 5%.
- So the rise is mostly "it doesn't work", plus one formula change and one packaging problem;
  skin reactions went down, not up.
- Checks: 1,100 of 1,100 labeled, all within the 7 labels, all tied to a real low-star review.
  Hand check of 150 labels: pending.

## Finding 9: who writes the reviews (query 06)

`spark/reviewers.py` over all 49.7M reviews (8.0 min, 8/8 checks) and `queries/06_reviewers.sql`.

| Reviewer tier (reviews across 3 categories) | Share of Beauty reviews | 1–2 star share | Unverified | Avg rating |
|---|---|---|---|---|
| 1 review | 19.7% | 23.1% | 6.8% | 3.92 |
| 2–4 | 32.9% | 18.5% | 5.9% | 4.08 |
| 5–19 | 34.4% | 14.8% | 6.2% | 4.20 |
| 20–99 | 10.3% | 12.6% | 13.2% | 4.24 |
| 100+ (4,994 people) | 2.7% | **6.3%** | **80.2%** | 4.35 |

- **The heaviest reviewers are much kinder and mostly unverified**, consistent with programs like
  Amazon Vine that give reviewers free products (those reviews show as unverified).
- **Same-day 5-star bursts** (≥ 10 reviews on one product in a day, ≥ 90% 5 stars): 26,870 product-days
  in all. In Beauty they peaked in 2020 (0.89% of reviews) and fell after. Among the 260 brands, brands
  with > 1% of reviews in bursts went from **27 in 2019 to 7 in 2022**.
- **Bursts in 2019 do not predict later slipping** (correlation +0.035).
- **Losing power reviewers goes with slipping** (correlation −0.21), because they give fewer low stars.
  **But the 11 slipping brands rose as much or more without them**: TecUnite +45.9 pts with all
  reviewers, +47.7 without power reviewers; Irish Spring +16.1 vs +18.4. Their slide is real customers
  complaining more, not a change in who reviews.
- Checks: tiers add up to the known review counts in all 3 categories; brand-year counts = the Spark
  mart on 35,284 brand-years; All_Beauty burst reviews 184 in Spark and in DuckDB
  (`queries/check_reviewers_all_beauty.sql`).

## Finding 8: when each brand turned (every year 2015–2023)

Year by year from the Spark mart: each brand's 1–2 star share minus its category's (dashboard tab
"📅 Through the years"; a brand "turned" in the first year from which it stayed worse through 2022).

- **Always worse than the category since at least 2015:** WAHL (+2 in 2015, +11 in 2022, +13 in 2023),
  Conair, KISS, L'Oréal Paris, Maybelline, Philips, Alba Botanica.
- **Turned more recently:** COVERGIRL 2017; IMethod and TecUnite 2019; NYX, EAONE, HSI and LKE 2020;
  Revlon, SheaMoisture, wet n wild and Clean & Clear 2021.
- **Turned only in 2022:** BTYMS, Irish Spring (−10 in 2021 → +1 in 2022, the formula change), Viking
  Revolution, Essence.
- **Better than the category every year shown:** NIVEA, Bath & Body Works, Dove, Neutrogena, CeraVe, e.l.f.
- Why the headline still compares 2019 with 2022: year-to-year moves for a brand with ~1,000 reviews
  are mostly noise, 2020–2021 are COVID years, and 2023 is partial. The yearly view shows *when*;
  the two-snapshot comparison measures *how much*.

## Finding 7: big brands mostly move with their category

From the mart (any brand) and the 10 big brands loaded into Atlas with Claude labels (2019 vs 2022):

- Of the 20 most-reviewed brands of 2022, most sit within a few points of the category. They got worse
  *with* it, not faster: L'Oréal Paris +0.4 points beyond the category's change, Maybelline +2.1.
- Best big brand in 2022: **NIVEA** (−6.0 points vs the category). Furthest behind: **WAHL** (+10.8),
  then NYX (+6.5) and Conair (+6.3). e.l.f., Philips and NIVEA *improved* faster than the category.
- Most improved overall (≥ 1,000 reviews both years): Kopari −15.6, Clairol −13.2, No7 −11.7.
  Fan favorites (lowest 2022 low-star share, ≥ 3,000 reviews): O'Keeffe's 8.9%, Boldify 9.3%, AVON 11.7%.
- Big brands' complaints look different from the slipping brands': more smell / texture (25% vs 13% of
  labeled low-star reviews) and irritation (11% vs 7%), less "not effective" (26% vs 40%), and smaller
  shifts (at most ±18 points per brand vs ±36). Biggest: NIVEA smell / texture +18, Dove packaging +18,
  L'Oréal "not effective" +16.
- Checks: 379,300 reviews in Atlas = Spark's mart on all 20 brand-years; 1,000 labels, 0 failures.

## Finding 6: text search on every low-star review confirms the labels (query 05)

Atlas Search over **all** 10,325 low-star reviews of the 11 brands in 2019 and 2022, not just the
1,100 Claude labeled (`mongo/q05_search_phrases.py`). Mentions per 100 low-star reviews:

| Brand | Theme | 2019 | 2022 | Example (2022) |
|---|---|---|---|---|
| Alba Botanica | sprayer | 5.5 | **31.2** | "Could not press nozzle with normal pressure." |
| Irish Spring | formula change | 1.5 | **10.4** | "The new formula has something in it that I'm allergic to." |
| Clean & Clear | formula change | 0.8 | **9.2** | "...the terrible formula change" |
| Clean & Clear | fake / knock-off | 0.8 | **8.9** | "Received a knock off that doesn't smell or look like clean and clear." |
| CRYSTAL Deodorant | formula change | 1.1 | **4.3** | "the new formula this year (2022) doesn't work at all" |

- Two independent methods (Claude reading 1,100 reviews; keyword search over 10,325) point at
  the **same brands and the same causes**.
- Claude found one the keywords missed: Alba Botanica's "packaging" rise was spray sunscreens that
  would not spray, not leaks ("leak" mentions fell 11.8 → 7.1). The sprayer theme was added after.
- Skin complaints fell overall (5.6 → 3.4 per 100), matching the labels.
- Checks: Atlas Search vs a DuckDB regex over the same export: formula 152 vs 143 (+6%), leak
  267 vs 271 (−1.5%). An early version failed this check (619 vs 226): the English analyzer drops
  stop words, so "not the same" matched every "same". That phrase was removed.

## Finding 3: ratings are J-shaped

Beauty_and_Personal_Care: 1★ 11.9% · 2★ 5.3% · 3★ 7.2% · 4★ 10.9% · 5★ 64.7%.

## Checks that passed

- Query 07: query 02's "rise above category" for the 11 flagged brands, computed in MQL on Atlas,
  in SQL on the raw export (DuckDB) and from Spark's mart: identical on all 11 to 1e-9
  (TecUnite +39.9087, BTYMS +20.1256, ... Clean & Clear +9.0336).

- All_Beauty: 701,528 rows before and after the product join (no fan-out).
- Spark vs DuckDB: identical counts and rates on all 24 All_Beauty years.
- TecUnite 17.3% → 63.4% in both the Spark mart and DuckDB.
- Review volume grew from 41K (2010) to 3.7M (2021) in Beauty, so compare rates, not counts.
