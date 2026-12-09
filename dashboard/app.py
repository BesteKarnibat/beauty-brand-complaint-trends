"""Beauty brand complaint trends - the dashboard for the final.

Run (repo root, after infra/fetch_local.sh):
    .venv/bin/streamlit run dashboard/app.py

Five tabs: Overview · Brand deep-dive · Why (complaints) · Did it matter · Live.
Reads:
  - DuckDB on the Platinum layer (marts/, results/) and the query files in queries/: local copies by
    default, or straight from GCS when DATA_ROOT=gs://adsp32030-amazon-reviews (Cloud Run)
  - MongoDB Atlas (MONGODB_URI in .env): beauty.reviews (+ Atlas Search), beauty.complaint_label
    (Claude labels), beauty.live_reviews / live_brand_stats (the Pub/Sub feed; refreshed every 2 s)

Colors follow the dataviz skill and were run through its palette validator:
  categorical  blue #257de0 · orange #f47230 · aqua #00b894 (passes all-pairs; orange and aqua are
               under 3:1 on white, so lines carry direct labels and every chart has a table view)
  emphasis     one hue + gray #b8b8b8 for context
  diverging    blue #257de0 <-> gray #efefef <-> red #ec4647, every cell labeled with its value
Charts sit on white cards (the surface the palette was validated on); the blush page and the hero
gradient are decoration only.
"""
import os
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
CAT = "Beauty_and_Personal_Care"
BLUE, ORANGE, AQUA, RED = "#257de0", "#f47230", "#00b894", "#ec4647"
GRAY, MID, INK, INK2, GRIDC = "#b8b8b8", "#efefef", "#191919", "#666666", "#ececec"
LABELS = ["not_effective", "packaging_leak", "smell_texture", "fake_or_wrong",
          "irritation", "formula_change", "other"]
LABEL_NAMES = {"not_effective": "Not effective", "packaging_leak": "Packaging / leak",
               "smell_texture": "Smell / texture", "fake_or_wrong": "Fake / wrong item",
               "irritation": "Irritation", "formula_change": "Formula change", "other": "Other"}
CAT_NAMES = {"Beauty_and_Personal_Care": "Beauty & Personal Care", "All_Beauty": "All Beauty",
             "Health_and_Household": "Health (baseline)"}
THEMES = {   # same phrases as mongo/q05_search_phrases.py
    "Formula change": ["new formula", "changed the formula", "formula changed", "reformulated"],
    "Leaks": ["leak", "broken pump", "arrived broken", "spilled"],
    "Sprayer": ["sprayer", "nozzle", "won't spray", "doesn't spray", "will not spray", "does not spray"],
    "Skin reaction": ["rash", "burning", "broke out", "breakout", "allergic reaction", "itchy"],
    "Fake / knock-off": ["fake", "counterfeit", "expired", "knock off"],
}

st.set_page_config(page_title="Beauty Complaint Radar", page_icon="💄", layout="wide")

# ------------------------------------------------------------------ look and feel
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=Inter:wght@400;500;600&display=swap');
html, body, [class*="css"], .stMarkdown, p, li, label { font-family: 'Inter', sans-serif; }
.stApp { background: #fbf7f5; }
h1, h2, h3 { font-family: 'Playfair Display', serif !important; letter-spacing: -0.01em; color: #191919; }
.block-container { padding-top: 1.6rem; max-width: 1280px; }
.hero { background: linear-gradient(120deg, #fde4ec 0%, #f3e8fb 55%, #e6f0fd 100%);
        border-radius: 22px; padding: 30px 36px 26px; margin-bottom: 18px; border: 1px solid rgba(11,11,11,0.06); }
.hero .kicker { text-transform: uppercase; letter-spacing: .14em; font-size: 12px; color: #8a5a6a; font-weight: 600; }
.hero h1 { font-size: 40px; line-height: 1.12; margin: 6px 0 10px; }
.hero p { color: #4a4a4a; font-size: 16px; max-width: 900px; margin: 0; }
.chip { display: inline-block; background: rgba(255,255,255,.75); border: 1px solid rgba(11,11,11,.08);
        border-radius: 999px; padding: 3px 11px; margin: 12px 6px 0 0; font-size: 12.5px; color: #444; }
.kpi { background: #fff; border-radius: 16px; padding: 16px 18px; border: 1px solid rgba(11,11,11,.07);
       box-shadow: 0 1px 2px rgba(0,0,0,.03); height: 100%; }
.kpi .v { font-family: 'Playfair Display', serif; font-size: 30px; font-weight: 700; color: #191919; line-height: 1.1; }
.kpi .l { font-size: 12.5px; color: #666; margin-top: 4px; }
.kpi .d { font-size: 12.5px; margin-top: 6px; font-weight: 600; }
.up { color: #c0392b; } .down { color: #006c10; } .flat { color: #666; }
.card-title { font-family: 'Playfair Display', serif; font-size: 21px; font-weight: 700; margin: 2px 0 2px; }
.card-sub { color: #666; font-size: 13.5px; margin-bottom: 8px; }
.insight { background: #fff6f8; border-left: 4px solid #e8a0b4; border-radius: 10px; padding: 12px 16px;
           color: #3a3a3a; font-size: 14.5px; margin: 6px 0 4px; }
.quote { background: #fff; border-radius: 14px; padding: 14px 16px; border: 1px solid rgba(11,11,11,.07);
         font-size: 14px; color: #333; height: 100%; }
.quote .stars { color: #d4a017; letter-spacing: 1px; font-size: 13px; }
.quote .tag { display:inline-block; font-size: 11.5px; color:#8a5a6a; background:#fde4ec; border-radius: 999px; padding: 1px 9px; margin-top: 8px; }
div[data-testid="stVerticalBlockBorderWrapper"] { background: #fff; border-radius: 18px !important; }
button[data-baseweb="tab"] { font-size: 15px; font-weight: 600; }
.lb { background:#fff; border-radius:16px; padding:14px 16px; border:1px solid rgba(11,11,11,.07); height:100%; }
.lb h4 { font-family:'Playfair Display',serif; margin:0 0 2px; font-size:19px; }
.lb .s { color:#666; font-size:12.5px; margin-bottom:8px; }
.lb .row { display:flex; justify-content:space-between; align-items:center; padding:6px 0; border-top:1px solid #f1ecea; font-size:14px; }
.lb .row b { font-weight:600; } .lb .num { color:#444; font-variant-numeric: tabular-nums; }
.rc { background:#fff; border-radius:16px; padding:14px 14px 12px; border:1px solid rgba(11,11,11,.07); height:100%; text-align:center; }
.rc .g { font-family:'Playfair Display',serif; font-size:40px; font-weight:700; line-height:1; margin:6px 0 4px; }
.rc .n { font-weight:600; font-size:14px; min-height:36px; } .rc .m { color:#666; font-size:12.5px; }
.gA { color:#006c10; } .gB { color:#2c7a3a; } .gC { color:#8a6d00; } .gD { color:#b4531f; } .gF { color:#c0392b; }
.badge { display:inline-block; font-size:11.5px; border-radius:999px; padding:1px 9px; margin-top:6px; font-weight:600; }
.badge.good { background:#e5f4e7; color:#006c10; } .badge.bad { background:#fde7e7; color:#b03030; } .badge.flat { background:#f0f0f0; color:#555; }
.crown { font-size:22px; }
.game { background: linear-gradient(135deg, #fff 0%, #fff6f8 100%); border-radius:20px; padding:22px 26px; border:1px solid rgba(11,11,11,.07); font-size:17px; line-height:1.55; color:#2a2a2a; }
.game .stars { color:#d4a017; font-size:18px; letter-spacing:2px; }
.mask { background:#e9d7de; color:#e9d7de; border-radius:4px; padding:0 6px; }
</style>
""", unsafe_allow_html=True)


def kpi(col, value, label, delta=None, good_when_down=True):
    cls = "flat"
    if delta is not None and delta != 0:
        cls = ("down" if delta < 0 else "up") if good_when_down else ("up" if delta < 0 else "down")
    d = f'<div class="d {cls}">{"▲" if (delta or 0) > 0 else "▼" if (delta or 0) < 0 else ""} {abs(delta):.1f} pts vs 2019</div>' if delta is not None else ""
    col.markdown(f'<div class="kpi"><div class="v">{value}</div><div class="l">{label}</div>{d}</div>',
                 unsafe_allow_html=True)


def card_title(title, sub=None):
    st.markdown(f'<div class="card-title">{title}</div>' + (f'<div class="card-sub">{sub}</div>' if sub else ""),
                unsafe_allow_html=True)


def style(chart, height=320):
    return (chart.properties(height=height)
            .configure(font="Inter", background="#ffffff")
            .configure_axis(gridColor=GRIDC, domainColor="#c2c2c2", labelColor=INK2, titleColor=INK2,
                            tickColor="#c2c2c2", labelFontSize=12, titleFontSize=12, titleFontWeight=500)
            .configure_view(strokeWidth=0)
            .configure_legend(labelColor=INK2, titleColor=INK2, orient="top", labelFontSize=12))


# ------------------------------------------------------------------ data
# DATA_ROOT: where DuckDB reads the Platinum files. Locally "local" (the copies made by
# infra/fetch_local.sh); on Cloud Run "gs://adsp32030-amazon-reviews", read straight from the bucket
# through gcsfs with the service account's credentials. Every query is written with 'local/...' paths
# and rewritten here, so the query files in queries/ work unchanged in both places.
DATA_ROOT = os.environ.get("DATA_ROOT", "local").rstrip("/")


@st.cache_resource
def duck():
    con = duckdb.connect()
    if DATA_ROOT.startswith("gs://"):
        import logging
        import gcsfs
        # gcsfs's read-ahead leaves finished-but-unawaited tasks when DuckDB closes a file; asyncio then
        # logs "Task was destroyed but it is pending!". Results are complete (checked against local
        # copies), so keep that one logger quiet instead of flooding the Cloud Run logs.
        logging.getLogger("asyncio").setLevel(logging.CRITICAL)
        token = None
        if os.environ.get("GCS_TOKEN_FROM_GCLOUD"):      # local testing: borrow the gcloud login
            import subprocess
            from google.oauth2.credentials import Credentials
            token = Credentials(subprocess.run(["gcloud", "auth", "print-access-token"], check=True,
                                               capture_output=True, text=True).stdout.strip())
        con.register_filesystem(gcsfs.GCSFileSystem(project="adsp32030-finalproject", token=token))
    return con


def sql(q):
    if DATA_ROOT != "local":
        q = q.replace("'local/", f"'{DATA_ROOT}/")
    return duck().sql(q).df()


@st.cache_resource
def mongo():
    """Atlas, read-only. MONGODB_URI_RO (env var on Cloud Run, from Secret Manager), else .env."""
    uri = os.environ.get("MONGODB_URI_RO") or os.environ.get("MONGODB_URI")
    if not uri:
        lines = dict(l.strip().split("=", 1) for l in open(ROOT / ".env") if "=" in l)
        uri = lines.get("MONGODB_URI_RO") or lines["MONGODB_URI"]
    return MongoClient(uri.strip("'\""), serverSelectionTimeoutMS=15000)["beauty"]


@st.cache_data(ttl=3600)
def category_year():
    return sql("SELECT category, year, n_reviews, low_star_rate FROM read_csv_auto('local/results/category_year/*.csv') "
               "WHERE year BETWEEN 2010 AND 2023 ORDER BY category, year")


@st.cache_data(ttl=3600)
def headline():
    return sql(f"""SELECT (SELECT SUM(n_reviews) FROM read_csv_auto('local/results/category_year/*.csv')) AS reviews,
                          (SELECT COUNT(DISTINCT brand_key) FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
                           WHERE category = '{CAT}') AS brands""").iloc[0]


@st.cache_data(ttl=3600)
def risers():
    return sql((ROOT / "queries/02_rise_above_category.sql").read_text().strip().rstrip(";"))


@st.cache_data(ttl=3600)
def brand_years(brand_key):
    return sql(f"""SELECT year, n_reviews, low_star_rate, low_star_rate_verified, share_of_category_reviews
                   FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
                   WHERE category = '{CAT}' AND brand_key = '{brand_key}' ORDER BY year""")


@st.cache_data(ttl=3600)
def outcome_groups():
    return sql((ROOT / "queries/03_complaints_vs_share.sql").read_text().strip().rstrip(";"))


@st.cache_data(ttl=3600)
def outcome_points():
    return sql(f"""
        WITH b AS (SELECT * FROM read_parquet('local/marts/brand_year_metrics/*.parquet') WHERE category = '{CAT}')
        SELECT b19.brand_key, b19.brand_example AS brand,
               100 * ((b22.low_star_rate - b22.cat_low_star_rate) - (b19.low_star_rate - b19.cat_low_star_rate)) AS rise,
               100 * (b23.share_of_category_reviews / b22.share_of_category_reviews - 1) AS share_next,
               b22.n_reviews AS n22
        FROM b b19 JOIN b b22 ON b22.brand_key = b19.brand_key AND b19.year = 2019 AND b22.year = 2022
        JOIN b b23 ON b23.brand_key = b19.brand_key AND b23.year = 2023
        WHERE b19.n_reviews >= 1000 AND b22.n_reviews >= 1000""")


@st.cache_data(ttl=3600)
def brand_table():
    """Every Beauty brand with >= 1,000 reviews in 2019 and 2022 (259), with its 2019 vs 2022 numbers."""
    return sql(f"""
        WITH b AS (SELECT * FROM read_parquet('local/marts/brand_year_metrics/*.parquet') WHERE category = '{CAT}')
        SELECT b19.brand_key, b22.brand_example AS brand, b19.n_reviews AS n19, b22.n_reviews AS n22,
               b19.low_star_rate AS r19, b22.low_star_rate AS r22, b22.avg_rating AS avg22,
               100 * ((b22.low_star_rate - b22.cat_low_star_rate) - (b19.low_star_rate - b19.cat_low_star_rate)) AS rise,
               100 * (b22.low_star_rate - b22.cat_low_star_rate) AS vs_cat22,
               b22.share_of_category_reviews AS share22
        FROM b b19 JOIN b b22 ON b22.brand_key = b19.brand_key AND b19.year = 2019 AND b22.year = 2022
        WHERE b19.n_reviews >= 1000 AND b22.n_reviews >= 1000""")


@st.cache_data(ttl=3600)
def brand_history(keys):
    ks = ", ".join(f"'{k}'" for k in keys)
    return sql(f"""SELECT brand_key, brand_example AS brand, year, n_reviews, low_star_rate, avg_rating,
                          share_of_category_reviews FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
                   WHERE category = '{CAT}' AND brand_key IN ({ks}) AND year BETWEEN 2015 AND 2023 AND n_reviews >= 200
                   ORDER BY brand_key, year""")


@st.cache_data(ttl=3600)
def brand_gaps(keys):
    """Every year 2015-2023 for these brands: low-star share minus the category's, from the Spark mart."""
    ks = ", ".join(f"'{k}'" for k in keys)
    df = sql(f"""SELECT brand_key, year, n_reviews, low_star_rate, cat_low_star_rate,
                        100 * (low_star_rate - cat_low_star_rate) AS gap
                 FROM read_parquet('local/marts/brand_year_metrics/*.parquet')
                 WHERE category = '{CAT}' AND brand_key IN ({ks}) AND year BETWEEN 2015 AND 2023
                 ORDER BY brand_key, year""")
    df["yoy"] = df.groupby("brand_key").gap.diff()        # change in the gap from the year before (points)
    return df


def turning_point(g):
    """First year from which the gap stays above zero through 2022 (2023 is partial, so not required)."""
    g = g[(g.year <= 2022) & (g.n_reviews >= 500)].sort_values("year")
    above = (g.gap > 0).tolist()
    for i, y in enumerate(g.year):
        if all(above[i:]):
            return int(y)
    return None

def grade(vs_cat):
    """Report-card grade from the 2022 low-star share minus the category's (points)."""
    for g, cut in [("A", -3), ("B", 0), ("C", 3), ("D", 6)]:
        if vs_cat <= cut:
            return g
    return "F"


def trend_badge(rise):
    if rise <= -2:
        return '<span class="badge good">▼ improving</span>'
    if rise >= 2:
        return '<span class="badge bad">▲ slipping</span>'
    return '<span class="badge flat">● steady</span>'


# Two groups of brands with review-level data in Atlas (see mongo/load_reviews.py --group):
#   flagged - the 11 slipping brands, all years:   beauty.reviews        + beauty.complaint_label
#   famous  - 10 well-known brands (L'Oreal, Maybelline, NYX, ...), 2019 and 2022 only:
#                                                  beauty.famous_reviews + beauty.famous_complaint_label
COLL = {"flagged": ("reviews", "complaint_label"), "famous": ("famous_reviews", "famous_complaint_label")}


@st.cache_data(ttl=3600)
def brands_in(group):
    rows = mongo()[COLL[group][0]].aggregate([{"$group": {"_id": "$brand_key", "name": {"$first": "$brand_name"}}}])
    return dict(sorted(((r["name"], r["_id"]) for r in rows), key=lambda t: t[0].lower()))


def flagged():
    return brands_in("flagged")


@st.cache_data(ttl=3600)
def monthly(brand_key, group="flagged"):
    rows = mongo()[COLL[group][0]].aggregate([
        {"$match": {"brand_key": brand_key, "year": {"$gte": 2017}}},
        {"$group": {"_id": {"y": {"$year": "$review_ts"}, "m": {"$month": "$review_ts"}},
                    "n": {"$sum": 1}, "low": {"$sum": {"$cond": [{"$lte": ["$rating", 2]}, 1, 0]}}}}])
    df = pd.DataFrame([{"month": pd.Timestamp(r["_id"]["y"], r["_id"]["m"], 1), "n": r["n"], "low": r["low"]}
                       for r in rows]).sort_values("month")
    df["rate"] = df.low / df.n
    df["roll3"] = df.low.rolling(3, min_periods=3).sum() / df.n.rolling(3, min_periods=3).sum()
    # Lasting shift: 1-2 star share in the 6 months from this one minus the 6 months before it
    after = df.low[::-1].rolling(6, min_periods=6).sum()[::-1] / df.n[::-1].rolling(6, min_periods=6).sum()[::-1]
    before = (df.low.rolling(6, min_periods=6).sum() / df.n.rolling(6, min_periods=6).sum()).shift(1)
    df["step"] = after - before
    return df


@st.cache_data(ttl=3600)
def stars(brand_key, group="flagged"):
    rows = mongo()[COLL[group][0]].aggregate([
        {"$match": {"brand_key": brand_key, "year": {"$in": [2019, 2022]}}},
        {"$group": {"_id": {"y": "$year", "r": "$rating"}, "n": {"$sum": 1}}}])
    df = pd.DataFrame([{"year": str(r["_id"]["y"]), "stars": int(r["_id"]["r"]), "n": r["n"]} for r in rows])
    df["share"] = df.n / df.groupby("year").n.transform("sum")
    return df


@st.cache_data(ttl=3600)
def mix_all(group="flagged"):
    rows = mongo()[COLL[group][1]].aggregate([
        {"$group": {"_id": {"b": "$brand_key", "y": "$year", "l": "$label"}, "n": {"$sum": 1}}}])
    df = pd.DataFrame([{"brand_key": r["_id"]["b"], "year": r["_id"]["y"], "label": r["_id"]["l"], "n": r["n"]}
                       for r in rows], columns=["brand_key", "year", "label", "n"])
    full = pd.MultiIndex.from_product([df.brand_key.unique(), [2019, 2022], LABELS],
                                      names=["brand_key", "year", "label"]).to_frame(index=False)
    df = full.merge(df, how="left").fillna({"n": 0})
    df["share"] = df.n / df.groupby(["brand_key", "year"]).n.transform("sum")
    df["complaint"] = df.label.map(LABEL_NAMES)
    return df


@st.cache_data(ttl=3600)
def voices(brand_key, label, group="flagged"):
    return list(mongo()[COLL[group][1]].find(
        {"brand_key": brand_key, "year": 2022, "label": label},
        {"evidence": 1, "confidence": 1, "rating": 1}).sort("confidence", -1).limit(3))


@st.cache_data(ttl=3600)
def theme_rates(group="flagged"):
    db = mongo()
    col = db[COLL[group][0]]
    low = {(r["_id"]["b"], r["_id"]["y"]): r["n"] for r in col.aggregate([
        {"$match": {"rating": {"$lte": 2}, "year": {"$in": [2019, 2022]}}},
        {"$group": {"_id": {"b": "$brand_key", "y": "$year"}, "n": {"$sum": 1}}}])}
    out = []
    for theme, phrases in THEMES.items():
        for r in col.aggregate([
                {"$search": {"index": "review_text", "compound": {
                    "should": [{"phrase": {"query": p, "path": ["title", "text"]}} for p in phrases],
                    "minimumShouldMatch": 1,
                    "filter": [{"range": {"path": "rating", "lte": 2}}, {"in": {"path": "year", "value": [2019, 2022]}}]}}},
                {"$group": {"_id": {"b": "$brand_key", "y": "$year"}, "n": {"$sum": 1}}}]):
            k = (r["_id"]["b"], r["_id"]["y"])
            out.append({"theme": theme, "brand_key": k[0], "year": k[1], "per100": 100 * r["n"] / low[k]})
    df = pd.DataFrame(out)
    full = pd.MultiIndex.from_product([list(THEMES), sorted({k[0] for k in low}), [2019, 2022]],
                                      names=["theme", "brand_key", "year"]).to_frame(index=False)
    return full.merge(df, how="left").fillna({"per100": 0})


def search(brand_key, phrase, year, group="flagged", limit=4):
    return list(mongo()[COLL[group][0]].aggregate([
        {"$search": {"index": "review_text", "compound": {
            "must": [{"phrase": {"query": phrase, "path": ["title", "text"]}}],
            "filter": [{"equals": {"path": "brand_key", "value": brand_key}},
                       {"equals": {"path": "year", "value": year}},
                       {"range": {"path": "rating", "lte": 2}}]},
            "highlight": {"path": "text"}}},
        {"$limit": limit},
        {"$project": {"title": 1, "text": 1, "rating": 1, "hl": {"$meta": "searchHighlights"}}}]))


def dodge(df, gap):
    """Spread direct labels so none sit closer than `gap` (in value units): returns column y_label."""
    df = df.sort_values("v", ascending=False).copy()
    ys, prev = [], None
    for v in df.v:
        y = v if prev is None else min(v, prev - gap)
        ys.append(y); prev = y
    df["y_label"] = ys
    return df


def star_str(r):
    r = int(r)
    return "★" * r + "☆" * (5 - r)


names = flagged()
famous = brands_in("famous")
key_to_name = {v: k for k, v in {**names, **famous}.items()}
GROUP_LABELS = {"flagged": "🚩 11 slipping brands", "famous": "🌟 10 big brands"}


def group_picker(key):
    """Segmented control between the two groups (the famous one only once it is loaded)."""
    opts = ["flagged"] + (["famous"] if famous else [])
    g = st.segmented_control("Brands", opts, default="flagged", format_func=GROUP_LABELS.get, key=key)
    return g or "flagged"
cy = category_year()
beauty = cy[cy.category == CAT].set_index("year").low_star_rate
c19, c22 = beauty[2019], beauty[2022]
h = headline()

# ------------------------------------------------------------------ hero
st.markdown(f"""
<div class="hero">
  <div class="kicker">Beauty Complaint Radar · Amazon reviews 2000–2023</div>
  <h1>Which beauty brands are getting worse faster than their category, and why?</h1>
  <p>For buyers and distributors deciding what to stock: every brand is compared with its own category,
     because the whole category got worse. {h.reviews / 1e6:.1f} million reviews, cleaned in Spark, explained with
     Claude and MongoDB Atlas Search, and checked twice by a second engine.</p>
  <span class="chip">Spark on Dataproc</span><span class="chip">GCS Bronze → Platinum</span>
  <span class="chip">DuckDB</span><span class="chip">MongoDB Atlas + Search</span>
  <span class="chip">Claude labels</span><span class="chip">Pub/Sub live feed</span>
</div>""", unsafe_allow_html=True)

t_over, t_famous, t_years, t_face, t_brand, t_why, t_matter, t_game, t_live = st.tabs(
    ["✦ Overview", "🌟 Big brands", "📅 Through the years", "⚖️ Face-off", "🔍 Brand deep-dive", "💬 Complaint map", "📉 Did it matter?",
     "🎲 Guess the brand", "🔴 Live feed"])
bt = brand_table()

# ================================================================== OVERVIEW
with t_over:
    k = st.columns(5)
    kpi(k[0], f"{h.reviews / 1e6:.1f}M", "reviews after removing 495K duplicates")
    kpi(k[1], f"{h.brands / 1e3:.0f}K", "beauty brands tracked")
    kpi(k[2], f"{100 * c22:.1f}%", "of 2022 beauty reviews are 1–2 stars", 100 * (c22 - c19))
    kpi(k[3], "11", "brands flagged: complaints rose 8–40 pts faster than the category")
    kpi(k[4], "2×", "share loss the year after for the biggest risers")
    st.write("")

    left, right = st.columns([1.05, 1])
    with left, st.container(border=True):
        card_title("The whole category got worse", "Share of reviews that are 1–2 stars, by category and year")
        d = cy.copy()
        d["series"] = d.category.map(CAT_NAMES)
        order = [CAT_NAMES[c] for c in ["Beauty_and_Personal_Care", "Health_and_Household", "All_Beauty"]]
        col = alt.Scale(domain=order, range=[BLUE, ORANGE, AQUA])
        base = alt.Chart(d).encode(x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0, values=list(range(2010, 2024, 2)))),
                                   y=alt.Y("low_star_rate:Q", title=None, axis=alt.Axis(format="%")),
                                   color=alt.Color("series:N", scale=col, legend=alt.Legend(title=None)))
        hov = alt.selection_point(fields=["year"], nearest=True, on="pointerover", empty=False)
        ch = (base.mark_line(strokeWidth=2.2)
              + base.mark_point(size=60, filled=True).encode(
                  opacity=alt.condition(hov, alt.value(1), alt.value(0)),
                  tooltip=[alt.Tooltip("series:N", title="Category"), alt.Tooltip("year:O", title="Year"),
                           alt.Tooltip("low_star_rate:Q", title="1–2 star share", format=".1%"),
                           alt.Tooltip("n_reviews:Q", title="Reviews", format=",")]).add_params(hov)
              + alt.Chart(d).mark_rule(color="#c2c2c2").encode(x="year:O").transform_filter(hov))
        ends = dodge(d[d.year == d.year.max()].assign(v=lambda x: x.low_star_rate), 0.02)
        ch = ch + alt.Chart(ends).mark_text(align="left", dx=8, fontSize=11.5, fontWeight="bold").encode(
            x="year:O", y="y_label:Q", text="series:N", color=alt.Color("series:N", scale=col, legend=None))
        st.altair_chart(style(ch.properties(padding={"right": 125}), 300), use_container_width=True)
        st.markdown(f'<div class="insight">From 2019 to 2022 every category rose about 6 points (Beauty '
                    f'{100 * c19:.1f}% → {100 * c22:.1f}%). So a brand only has a real problem if it rose '
                    f'<b>faster than its category</b>.</div>', unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(d.pivot(index="year", columns="series", values="low_star_rate").style.format("{:.1%}"),
                         use_container_width=True)

    with right, st.container(border=True):
        card_title("The brands that fell fastest", "2019 → 2022, brands with ≥ 1,000 reviews in both years; hover a line")
        r = risers()
        slope = pd.concat([r.assign(year="2019", pct=r.pct_2019), r.assign(year="2022", pct=r.pct_2022)])
        cat_line = pd.DataFrame({"brand": ["Category"] * 2, "year": ["2019", "2022"],
                                 "pct": [100 * c19, 100 * c22], "rise_above_category_pts": [0, 0]})
        sel = alt.selection_point(fields=["brand"], on="pointerover", empty=False)
        x = alt.X("year:N", title=None, axis=alt.Axis(labelAngle=0, labelFontWeight=600), scale=alt.Scale(padding=0.1))
        y = alt.Y("pct:Q", title=None, axis=alt.Axis(format=".0f", labelExpr="datum.label + '%'"))
        lines = alt.Chart(slope).mark_line(strokeWidth=1.6).encode(
            x=x, y=y, detail="brand:N",
            color=alt.condition(sel, alt.value(BLUE), alt.value(GRAY)),
            opacity=alt.condition(sel, alt.value(1), alt.value(0.55)),
            tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("pct_2019:Q", title="2019 %"),
                     alt.Tooltip("pct_2022:Q", title="2022 %"),
                     alt.Tooltip("rise_above_category_pts:Q", title="Beyond category (pts)")]).add_params(sel)
        dots = alt.Chart(slope).mark_point(filled=True, size=40).encode(
            x=x, y=y, detail="brand:N", color=alt.condition(sel, alt.value(BLUE), alt.value(GRAY)))
        catl = alt.Chart(cat_line).mark_line(strokeWidth=3.2, color=ORANGE, strokeDash=[6, 3]).encode(x=x, y=y)
        top = dodge(slope[(slope.year == "2022") & slope.brand.isin(r.brand.head(5))].rename(columns={"pct": "v"}), 1.6)
        lab = alt.Chart(top).mark_text(align="left", dx=8, fontSize=11.5, color=INK).encode(
            x=x, y=alt.Y("y_label:Q"), text="brand:N")
        cat_lab = alt.Chart(cat_line[cat_line.year == "2022"]).mark_text(
            align="left", dx=8, fontSize=11.5, fontWeight="bold", color=ORANGE).encode(x=x, y=y, text=alt.value("Category"))
        st.altair_chart(style((lines + dots + catl + lab + cat_lab).properties(padding={"right": 120}), 340),
                        use_container_width=True)
        st.caption("Dashed orange = the category. TecUnite (17% → 63%) is just under the 1,000-review cutoff in 2022.")
        with st.expander("Table view"):
            st.dataframe(r, hide_index=True, use_container_width=True)

    # ---- leaderboards (all 259 brands with >= 1,000 reviews in 2019 and 2022)
    st.write("")
    card_title("🏆 The 2019 → 2022 leaderboards", "Brands with ≥ 1,000 reviews in both years. Points are measured "
               "against the category, which itself got 6 points worse.")
    medals = ["🥇", "🥈", "🥉", "4", "5"]

    def board(col, title, sub, df, val, fmt):
        rows = "".join(f'<div class="row"><span>{medals[i]}&nbsp; <b>{r.brand}</b></span>'
                       f'<span class="num">{fmt(r[val])}</span></div>' for i, (_, r) in enumerate(df.iterrows()))
        col.markdown(f'<div class="lb"><h4>{title}</h4><div class="s">{sub}</div>{rows}</div>', unsafe_allow_html=True)

    l1, l2, l3 = st.columns(3)
    board(l1, "✨ Glow-ups", "Improved most vs the category (points)", bt.nsmallest(5, "rise"), "rise", lambda v: f"{v:+.1f}")
    board(l2, "💖 Fan favorites", "Lowest 1–2 star share in 2022 (≥ 3,000 reviews)",
          bt[bt.n22 >= 3000].nsmallest(5, "r22"), "r22", lambda v: f"{100 * v:.1f}%")
    board(l3, "⚠️ Watch list", "Slipped most vs the category (points)", bt.nlargest(5, "rise"), "rise", lambda v: f"{v:+.1f}")

# ================================================================== BIG BRANDS
with t_famous:
    top = bt.nlargest(20, "n22").copy()
    top["grade"] = top.vs_cat22.map(grade)
    st.markdown('<div class="card-sub">The 20 most-reviewed beauty brands of 2022. <b>Grade</b> = how their 2022 share of '
                '1–2 star reviews compares with the category (A ≤ 3 points better · B better · C up to 3 worse · '
                'D up to 6 worse · F more than 6 worse). The badge shows the trend since 2019, also against the category.'
                '</div>', unsafe_allow_html=True)
    for start in range(0, 20, 5):
        cols = st.columns(5)
        for col, (_, r) in zip(cols, top.iloc[start:start + 5].iterrows()):
            col.markdown(f'<div class="rc"><div class="n">{r.brand}</div><div class="g g{r.grade}">{r.grade}</div>'
                         f'<div class="m">{100 * r.r22:.1f}% 1–2 star · {r.avg22:.2f} ★ avg</div>'
                         f'<div class="m">{r.vs_cat22:+.1f} pts vs category</div>{trend_badge(r.rise)}</div>',
                         unsafe_allow_html=True)
        st.write("")

    with st.container(border=True):
        card_title("Better or worse than the category?", "2022 share of 1–2 star reviews minus the category's (points); "
                   "blue = better than the category, red = worse")
        top["side"] = top.vs_cat22.map(lambda v: "Better than the category" if v < 0 else "Worse than the category")
        border = top.sort_values("vs_cat22").brand.tolist()          # one explicit order for every layer
        lo, hi = min(top.vs_cat22.min() - 2.5, -3), top.vs_cat22.max() + 2.5
        ch = alt.Chart(top).mark_bar(cornerRadiusEnd=4, height={"band": 0.7}).encode(
            y=alt.Y("brand:N", sort=border, title=None, axis=alt.Axis(labelLimit=220, labelOverlap=False)),
            x=alt.X("vs_cat22:Q", title="points vs category, 2022", scale=alt.Scale(domain=[lo, hi])),
            color=alt.Color("side:N", scale=alt.Scale(domain=["Better than the category", "Worse than the category"],
                                                      range=[BLUE, RED]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("vs_cat22:Q", title="vs category (pts)", format="+.1f"),
                     alt.Tooltip("r22:Q", title="1–2 star share 2022", format=".1%"),
                     alt.Tooltip("rise:Q", title="Change vs category since 2019 (pts)", format="+.1f"),
                     alt.Tooltip("n22:Q", title="2022 reviews", format=",")])
        ysort = alt.Y("brand:N", sort=border)
        txt = (alt.Chart(top).transform_filter("datum.vs_cat22 < 0").mark_text(align="right", dx=-6, fontSize=11.5, color=INK)
               .encode(y=ysort, x="vs_cat22:Q", text=alt.Text("vs_cat22:Q", format="+.1f"))
               + alt.Chart(top).transform_filter("datum.vs_cat22 >= 0").mark_text(align="left", dx=6, fontSize=11.5, color=INK)
               .encode(y=ysort, x="vs_cat22:Q", text=alt.Text("vs_cat22:Q", format="+.1f")))
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#8f8f8f").encode(x="x:Q")
        st.altair_chart(style(ch + txt + zero, 580), use_container_width=True)
        best, worst = top.nsmallest(1, "vs_cat22").iloc[0], top.nlargest(1, "vs_cat22").iloc[0]
        st.markdown(f'<div class="insight">Most big brands sit within a few points of the category: they got worse '
                    f'<i>with</i> it, not faster than it. <b>{best.brand}</b> is the best of the big names '
                    f'({best.vs_cat22:+.1f} pts); <b>{worst.brand}</b> is the furthest behind ({worst.vs_cat22:+.1f} pts).</div>',
                    unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(top[["brand", "grade", "r19", "r22", "vs_cat22", "rise", "avg22", "n22"]].style.format(
                {"r19": "{:.1%}", "r22": "{:.1%}", "vs_cat22": "{:+.1f}", "rise": "{:+.1f}", "avg22": "{:.2f}", "n22": "{:,}"}),
                hide_index=True, use_container_width=True)

# ================================================================== THROUGH THE YEARS
with t_years:
    st.markdown('<div class="card-sub">Every year from 2015 to 2023, each brand\'s share of 1–2 star reviews '
                '<b>minus its category\'s</b> that year (points). Blue = better than the category, red = worse. '
                'Faded cells have fewer than 500 reviews that year, so treat them as noisy. 2023 ends in September.</div>',
                unsafe_allow_html=True)
    which = st.segmented_control("Brands", ["big", "flagged", "pick"], default="big", key="years_group",
                                 format_func={"big": "🌟 Top 20 big brands", "flagged": "🚩 11 slipping brands",
                                              "pick": "✏️ Pick brands"}.get) or "big"
    if which == "big":
        keys = tuple(bt.nlargest(20, "n22").brand_key)
    elif which == "flagged":
        keys = tuple(names.values())
    else:
        chosen = st.multiselect("Brands", bt.sort_values("n22", ascending=False).brand.tolist(),
                                default=["CeraVe", "Dove", "e.l.f.", "NIVEA"], max_selections=20, key="years_pick")
        keys = tuple(bt[bt.brand.isin(chosen)].brand_key)
    if not keys:
        st.info("Pick at least one brand.")
    else:
        gp = brand_gaps(keys)
        gp["brand"] = gp.brand_key.map(lambda k: key_to_name.get(k) or bt.set_index("brand_key").brand.get(k, k))
        gp["thin"] = gp.n_reviews < 500
        gp["label"] = gp.gap.map(lambda v: f"{v:+.0f}")
        order = (gp[gp.year == 2022].sort_values("gap", ascending=False).brand.tolist()
                 + [b for b in gp.brand.unique() if b not in set(gp[gp.year == 2022].brand)])
        with st.container(border=True):
            card_title("The heat strip", "Points above (red) or below (blue) the category, by year")
            heat = alt.Chart(gp).mark_rect(cornerRadius=4, stroke="#ffffff", strokeWidth=2).encode(
                x=alt.X("year:O", title=None, axis=alt.Axis(orient="top", labelAngle=0, labelFontWeight=600)),
                y=alt.Y("brand:N", sort=order, title=None, axis=alt.Axis(labelLimit=220, labelOverlap=False)),
                color=alt.Color("gap:Q", title="pts", scale=alt.Scale(domain=[-15, 0, 15], range=[BLUE, MID, RED], clamp=True),
                                legend=alt.Legend(orient="right", gradientLength=200)),
                opacity=alt.condition("datum.thin", alt.value(0.35), alt.value(1)),
                tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("year:O", title="Year"),
                         alt.Tooltip("gap:Q", title="vs category (pts)", format="+.1f"),
                         alt.Tooltip("low_star_rate:Q", title="Brand 1–2 star share", format=".1%"),
                         alt.Tooltip("cat_low_star_rate:Q", title="Category share", format=".1%"),
                         alt.Tooltip("yoy:Q", title="Change from year before (pts)", format="+.1f"),
                         alt.Tooltip("n_reviews:Q", title="Reviews", format=",")])
            txt = alt.Chart(gp).mark_text(fontSize=11.5, fontWeight=600).encode(
                x="year:O", y=alt.Y("brand:N", sort=order), text="label:N",
                color=alt.condition("abs(datum.gap) >= 10", alt.value("#ffffff"), alt.value(INK)),
                opacity=alt.condition("datum.thin", alt.value(0.5), alt.value(1)))
            st.altair_chart(style(heat + txt, 34 * gp.brand.nunique() + 40), use_container_width=True)

            tps = {b: turning_point(g) for b, g in gp.groupby("brand")}
            slipped = sorted(((y, b) for b, y in tps.items() if y and y < 2022), key=lambda t: t[0])
            just_now = sorted(b for b, y in tps.items() if y == 2022)
            never = sorted(b for b, y in tps.items() if y is None)
            first_year = int(gp.year.min())
            lines = [f"<b>{b}</b> " + (f"every year since {y} (or earlier)" if y == first_year else f"since {y}")
                     for y, b in slipped]
            st.markdown('<div class="insight">⏱️ <b>Turning points</b> (first year a brand stayed worse than the '
                        'category through 2022): ' + (", ".join(lines) if lines else "none") +
                        (f". <b>Turned worse in 2022:</b> {', '.join(just_now)}" if just_now else "") +
                        (f". Better than the category in 2022: {', '.join(never)}".rstrip(".") + "." if never else ".")
                        + '</div>',
                        unsafe_allow_html=True)
            with st.expander("Table view"):
                st.dataframe(gp.pivot(index="brand", columns="year", values="gap").reindex(order).round(1),
                             use_container_width=True)

        with st.container(border=True):
            card_title("Year over year", "How much a brand's gap to the category changed from the year before")
            pick = st.selectbox("Brand", order, index=0, key="yoy_brand")
            one = gp[(gp.brand == pick) & gp.yoy.notna()].copy()
            one["dir"] = one.yoy.map(lambda v: "Got better vs the category" if v < 0 else "Got worse vs the category")
            yo = alt.Chart(one).mark_bar(cornerRadiusEnd=4, size=34).encode(
                x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("yoy:Q", title="change in gap (pts)"),
                color=alt.Color("dir:N", scale=alt.Scale(domain=["Got better vs the category", "Got worse vs the category"],
                                                        range=[BLUE, RED]), legend=alt.Legend(title=None)),
                opacity=alt.condition("datum.thin", alt.value(0.4), alt.value(1)),
                tooltip=[alt.Tooltip("year:O"), alt.Tooltip("yoy:Q", title="Change (pts)", format="+.1f"),
                         alt.Tooltip("gap:Q", title="Gap that year (pts)", format="+.1f"),
                         alt.Tooltip("n_reviews:Q", title="Reviews", format=",")])
            lab = (alt.Chart(one).transform_filter("datum.yoy >= 0").mark_text(fontSize=11.5, color=INK, dy=-8)
                   .encode(x="year:O", y="yoy:Q", text=alt.Text("yoy:Q", format="+.1f"))
                   + alt.Chart(one).transform_filter("datum.yoy < 0").mark_text(fontSize=11.5, color=INK, dy=10)
                   .encode(x="year:O", y="yoy:Q", text=alt.Text("yoy:Q", format="+.1f")))
            zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#8f8f8f").encode(y="y:Q")
            st.altair_chart(style(zero + yo + lab, 280), use_container_width=True)
            if len(one):
                w, bst = one.nlargest(1, "yoy").iloc[0], one.nsmallest(1, "yoy").iloc[0]
                st.markdown(f'<div class="insight"><b>{pick}</b>: worst year {int(w.year)} '
                            f'({w.yoy:+.1f} pts vs the year before), best year {int(bst.year)} ({bst.yoy:+.1f}). '
                            f'Faded bars are years with fewer than 500 reviews.</div>', unsafe_allow_html=True)

# ================================================================== FACE-OFF
with t_face:
    choices = bt.sort_values("n22", ascending=False).brand.tolist()
    defaults = [b for b in ["L’Oréal Paris", "Maybelline New York", "NYX PROFESSIONAL MAKEUP"] if b in choices]
    picks = st.multiselect("Pick 2 or 3 brands to compare", choices, default=defaults, max_selections=3)
    if len(picks) < 2:
        st.info("Pick at least two brands.")
    else:
        sel = bt[bt.brand.isin(picks)].set_index("brand").loc[picks]
        winner = sel.vs_cat22.idxmin()
        cols = st.columns(len(picks))
        for col, b in zip(cols, picks):
            r = sel.loc[b]
            g = grade(r.vs_cat22)
            crown = '<div class="crown">👑</div>' if b == winner else '<div class="crown">&nbsp;</div>'
            col.markdown(f'<div class="rc">{crown}<div class="n">{b}</div><div class="g g{g}">{g}</div>'
                         f'<div class="m">{100 * r.r19:.1f}% → <b>{100 * r.r22:.1f}%</b> 1–2 star (2019 → 2022)</div>'
                         f'<div class="m">{r.vs_cat22:+.1f} pts vs category · {r.avg22:.2f} ★ avg</div>'
                         f'<div class="m">{int(r.n22):,} reviews in 2022</div>{trend_badge(r.rise)}</div>',
                         unsafe_allow_html=True)
        st.write("")
        hist = brand_history(tuple(sel.brand_key))
        hist["brand"] = hist.brand_key.map(dict(zip(sel.brand_key, sel.index)))
        catd = cy[(cy.category == CAT) & (cy.year >= 2015)].assign(brand="Category")
        pal = alt.Scale(domain=picks + ["Category"], range=[BLUE, ORANGE, AQUA][:len(picks)] + [GRAY])
        a, b = st.columns(2)
        with a, st.container(border=True):
            card_title("Share of 1–2 star reviews", "By year, with the category dashed")
            both = pd.concat([hist[["brand", "year", "low_star_rate"]], catd[["brand", "year", "low_star_rate"]]])
            ch = alt.Chart(both).mark_line(strokeWidth=2.2, point=alt.OverlayMarkDef(size=36)).encode(
                x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("low_star_rate:Q", title=None, axis=alt.Axis(format="%")),
                color=alt.Color("brand:N", scale=pal, legend=alt.Legend(title=None, labelLimit=130, columns=2)),
                strokeDash=alt.condition("datum.brand == 'Category'", alt.value([6, 3]), alt.value([1, 0])),
                tooltip=[alt.Tooltip("brand:N"), alt.Tooltip("year:O"), alt.Tooltip("low_star_rate:Q", format=".1%")])
            st.altair_chart(style(ch, 320), use_container_width=True)
        with b, st.container(border=True):
            card_title("Share of all category reviews", "How much of the conversation each brand holds")
            ch = alt.Chart(hist).mark_line(strokeWidth=2.2, point=alt.OverlayMarkDef(size=36)).encode(
                x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("share_of_category_reviews:Q", title=None, axis=alt.Axis(format=".1%")),
                color=alt.Color("brand:N", scale=alt.Scale(domain=picks, range=[BLUE, ORANGE, AQUA][:len(picks)]),
                                legend=alt.Legend(title=None, labelLimit=130, columns=2)),
                tooltip=[alt.Tooltip("brand:N"), alt.Tooltip("year:O"),
                         alt.Tooltip("share_of_category_reviews:Q", title="Share", format=".2%"),
                         alt.Tooltip("n_reviews:Q", title="Reviews", format=",")])
            st.altair_chart(style(ch, 320), use_container_width=True)
        w = sel.loc[winner]
        st.markdown(f'<div class="insight">👑 <b>{winner}</b> wins on complaints: its 2022 share of 1–2 star reviews was '
                    f'{100 * w.r22:.1f}%, {w.vs_cat22:+.1f} points vs the category. '
                    + ("It also slipped the least since 2019." if sel.rise.idxmin() == winner
                       else f"But <b>{sel.rise.idxmin()}</b> improved the most since 2019 ({sel.rise.min():+.1f} pts).")
                    + '</div>', unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(hist.pivot_table(index="year", columns="brand", values="low_star_rate").style.format("{:.1%}"),
                         use_container_width=True)

# ================================================================== GUESS THE BRAND
with t_game:
    import random
    import re

    ss = st.session_state
    ss.setdefault("score", 0); ss.setdefault("played", 0); ss.setdefault("streak", 0); ss.setdefault("best", 0)

    def new_round():
        db = mongo()
        g = random.choice(["flagged", "famous"]) if famous else "flagged"   # half the rounds use the big brands
        pool = names if g == "flagged" else famous
        doc = next(db[COLL[g][0]].aggregate([
            {"$match": {"text_len": {"$gte": 70, "$lte": 420}, "rating": {"$in": [1, 2, 5]}}},
            {"$sample": {"size": 1}},
            {"$project": {"brand_key": 1, "brand_name": 1, "rating": 1, "title": 1, "text": 1, "year": 1, "product_title": 1}}]))
        words = {w for w in re.split(r"[^\w']+", doc["brand_name"]) if len(w) >= 3} | {doc["brand_key"]}
        words |= {"irish", "spring"} if doc["brand_key"] == "irishspring" else set()
        mask = lambda t: re.sub(r"(?i)\b(" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + r")\b",
                                '<span class="mask">brand</span>', t or "")
        others = random.sample([n for n in pool if pool[n] != doc["brand_key"]], 2)
        opts = others + [doc["brand_name"]]
        random.shuffle(opts)
        ss.round = {"answer": doc["brand_name"], "options": opts, "rating": int(doc["rating"]), "year": doc["year"],
                    "title": mask(doc.get("title")), "text": mask(doc["text"]), "product": doc.get("product_title") or ""}
        ss.picked = None

    def pick(o):
        if ss.picked is None:
            ss.picked = o
            ss.played += 1
            if o == ss.round["answer"]:
                ss.score += 1; ss.streak += 1; ss.best = max(ss.best, ss.streak)
            else:
                ss.streak = 0

    if "round" not in ss:
        new_round()
    r = ss.round
    k = st.columns(4)
    kpi(k[0], f"{ss.score}/{ss.played}", "correct guesses")
    kpi(k[1], f"🔥 {ss.streak}", "current streak")
    kpi(k[2], f"{ss.best}", "best streak")
    kpi(k[3], f"{100 * ss.score / ss.played:.0f}%" if ss.played else "—", "hit rate")
    st.write("")
    st.markdown(f'<div class="game"><div class="stars">{star_str(r["rating"])}</div><b>{r["title"]}</b><br>{r["text"]}'
                f'<div class="card-sub" style="margin-top:10px">A real Amazon review from {r["year"]}, brand names hidden.</div></div>',
                unsafe_allow_html=True)
    st.write("")
    st.markdown("**Which brand is it?**")
    oc = st.columns(3)
    for col, o in zip(oc, r["options"]):
        col.button(o, key=f"opt_{o}", use_container_width=True, on_click=pick, args=(o,), disabled=ss.picked is not None)
    if ss.picked is not None:
        if ss.picked == r["answer"]:
            st.success(f"💅 Yes! It's **{r['answer']}**. Product: {r['product'][:120]}")
        else:
            st.error(f"Not quite: it's **{r['answer']}**. Product: {r['product'][:120]}")
    st.button("Next review ✨", on_click=new_round, type="primary")
    st.caption("Reviews come from MongoDB Atlas ($sample): the 11 slipping brands and 10 big brands, "
               "1, 2 and 5 stars, 70–420 characters. The three choices always come from the same group.")

# ================================================================== BRAND DEEP-DIVE
with t_brand:
    grp = group_picker("dd_group")
    pool = names if grp == "flagged" else famous
    first = "Irish Spring" if grp == "flagged" else "L’Oréal Paris"
    bname = st.pills("Brand", list(pool), default=first, selection_mode="single", key=f"pill_{grp}") or first
    bk = pool[bname]
    by = brand_years(bk).set_index("year")
    mix = mix_all(grp)
    bm = mix[mix.brand_key == bk]
    m22 = bm[bm.year == 2022].set_index("label").share
    m19 = bm[bm.year == 2019].set_index("label").share
    top_label = (m22 - m19).idxmax() if len(m22) and len(m19) else None   # None until the brand is labeled
    rise = 100 * ((by.low_star_rate[2022] - c22) - (by.low_star_rate[2019] - c19))
    share_chg = 100 * (by.share_of_category_reviews[2023] / by.share_of_category_reviews[2022] - 1) if 2023 in by.index else None

    k = st.columns(5)
    kpi(k[0], f"{by.n_reviews.sum():,}", f"{bname} reviews, all years")
    kpi(k[1], f"{100 * by.low_star_rate[2022]:.1f}%", "of its 2022 reviews are 1–2 stars",
        100 * (by.low_star_rate[2022] - by.low_star_rate[2019]))
    kpi(k[2], f"{rise:+.1f}", "points vs the category's change, 2019 → 2022 (minus = better)")
    kpi(k[3], f"{share_chg:+.0f}%" if share_chg is not None else "—", "change in share of category reviews, 2022 → 2023")
    if top_label:
        kpi(k[4], LABEL_NAMES[top_label], f"fastest-growing complaint ({100 * m19[top_label]:.0f}% → {100 * m22[top_label]:.0f}%)")
    else:
        kpi(k[4], "—", "complaint labels not loaded yet")
    st.write("")

    a, b = st.columns([1.35, 1])
    with a, st.container(border=True):
      if grp == "famous":
        card_title("Month by month: 2019 vs 2022", f"{bname}: share of 1–2 star reviews in each calendar month "
                   "(Atlas holds 2019 and 2022 for the big brands)")
        mo = monthly(bk, grp)
        mo = mo[mo.n >= 10].assign(year=lambda d: d.month.dt.year.astype(str), mon=lambda d: d.month.dt.month)
        ch = alt.Chart(mo).mark_line(strokeWidth=2.4, point=alt.OverlayMarkDef(size=40)).encode(
            x=alt.X("mon:O", title=None, axis=alt.Axis(labelAngle=0, labelExpr="['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][datum.value]")),
            y=alt.Y("rate:Q", title=None, axis=alt.Axis(format="%")),
            color=alt.Color("year:N", scale=alt.Scale(domain=["2019", "2022"], range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("month:T", title="Month", format="%b %Y"), alt.Tooltip("rate:Q", title="1–2 star share", format=".1%"),
                     alt.Tooltip("n:Q", title="Reviews", format=",")])
        st.altair_chart(style(ch, 330), use_container_width=True)
        gap = mo.groupby("year").apply(lambda d: d.low.sum() / d.n.sum(), include_groups=False)
        if {"2019", "2022"} <= set(gap.index):
            st.markdown(f'<div class="insight">{bname}: {100 * gap["2019"]:.1f}% of 2019 reviews were 1–2 stars, '
                        f'{100 * gap["2022"]:.1f}% in 2022 ({100 * (gap["2022"] - gap["2019"]):+.1f} pts; the category '
                        f'moved {100 * (c22 - c19):+.1f}).</div>', unsafe_allow_html=True)
      else:
        card_title("When did it break?", f"{bname}: share of 1–2 star reviews by month (dots) and 3-month average (line)")
        mo = monthly(bk)
        mo = mo[mo.n >= 10]
        cat_m = cy[(cy.category == CAT) & (cy.year >= 2017)].assign(month=lambda d: pd.to_datetime(d.year.astype(str) + "-07-01"))
        xs = alt.X("month:T", title=None, axis=alt.Axis(format="%Y", tickCount="year"))
        pts = alt.Chart(mo).mark_circle(size=34, color=BLUE, opacity=0.35).encode(
            x=xs, y=alt.Y("rate:Q", title=None, axis=alt.Axis(format="%")),
            tooltip=[alt.Tooltip("month:T", title="Month", format="%b %Y"),
                     alt.Tooltip("rate:Q", title="1–2 star share", format=".0%"), alt.Tooltip("n:Q", title="Reviews")])
        roll = alt.Chart(mo).mark_line(color=BLUE, strokeWidth=2.4).encode(x=xs, y="roll3:Q")
        catm = alt.Chart(cat_m).mark_line(color=ORANGE, strokeWidth=2, strokeDash=[6, 3], point=alt.OverlayMarkDef(size=30)).encode(
            x=xs, y="low_star_rate:Q", tooltip=[alt.Tooltip("year:O", title="Category, year"),
                                                alt.Tooltip("low_star_rate:Q", title="1–2 star share", format=".1%")])
        endl = dodge(pd.DataFrame([{"month": mo.month.max(), "v": mo.roll3.dropna().iloc[-1], "t": bname},
                                   {"month": mo.month.max(), "v": cat_m.low_star_rate.iloc[-1], "t": "Category"}]), 0.025)
        lab = alt.Chart(endl).mark_text(align="left", dx=8, fontWeight="bold", fontSize=12).encode(
            x="month:T", y="y_label:Q", text="t:N",
            color=alt.Color("t:N", scale=alt.Scale(domain=[bname, "Category"], range=[BLUE, ORANGE]), legend=None))
        st.altair_chart(style((pts + roll + catm + lab).properties(padding={"right": 100}), 330), use_container_width=True)
        jump = mo.dropna(subset=["step"]).nlargest(1, "step")
        if len(jump) and jump.step.iloc[0] > 0:
            st.markdown(f'<div class="insight">The lasting break: from <b>{jump.month.iloc[0]:%B %Y}</b> the 1–2 star '
                        f'share ran <b>{100 * jump.step.iloc[0]:.0f} points higher</b> than in the six months before. '
                        f'Dashed orange = the category average for each year.</div>', unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(mo.assign(month=mo.month.dt.strftime("%Y-%m")), hide_index=True, use_container_width=True)

    with b, st.container(border=True):
        card_title("The star mix moved", f"{bname}: share of reviews at each star rating, 2019 vs 2022")
        sd = stars(bk, grp)
        ch = alt.Chart(sd).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("stars:O", sort="descending", title=None, axis=alt.Axis(labelExpr="datum.value + ' ★'")),
            yOffset=alt.YOffset("year:N", sort=["2019", "2022"]),
            x=alt.X("share:Q", title=None, axis=alt.Axis(format="%")),
            color=alt.Color("year:N", scale=alt.Scale(domain=["2019", "2022"], range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("year:N"), alt.Tooltip("stars:O", title="Stars"),
                     alt.Tooltip("share:Q", title="Share", format=".1%"), alt.Tooltip("n:Q", title="Reviews", format=",")])
        st.altair_chart(style(ch, 330), use_container_width=True)
        v19, v22 = by.low_star_rate_verified.get(2019), by.low_star_rate_verified.get(2022)
        if pd.notna(v19) and pd.notna(v22):
            st.caption(f"Verified buyers only: {100 * v19:.1f}% → {100 * v22:.1f}% low-star, so the rise is not driven by unverified reviews.")

    c, d2 = st.columns([1, 1.25])
    with c, st.container(border=True):
        card_title("What the complaints were about", "Claude's label on 50 low-star reviews per year")
        ch = alt.Chart(bm).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("complaint:N", sort=[LABEL_NAMES[l] for l in LABELS], title=None),
            yOffset=alt.YOffset("year:N"),
            x=alt.X("share:Q", title=None, axis=alt.Axis(format="%")),
            color=alt.Color("year:N", scale=alt.Scale(domain=[2019, 2022], range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("complaint:N"), alt.Tooltip("year:N"), alt.Tooltip("share:Q", format=".0%"),
                     alt.Tooltip("n:Q", title="Reviews")])
        st.altair_chart(style(ch, 320), use_container_width=True)
        st.caption("One review = 2 points; treat differences under ~15 points as noise.")

    with d2, st.container(border=True):
        card_title(f"In their words: {LABEL_NAMES[top_label].lower()}" if top_label else "In their words",
                   "Claude's evidence quotes from 2022, most confident first")
        qs = voices(bk, top_label, grp) if top_label else []
        cols = st.columns(len(qs) or 1)
        for colq, q in zip(cols, qs):
            colq.markdown(f'<div class="quote"><div class="stars">{star_str(q["rating"])}</div>“{q["evidence"]}”'
                          f'<br><span class="tag">{LABEL_NAMES[top_label]} · {q["confidence"]:.0%}</span></div>',
                          unsafe_allow_html=True)
        st.write("")
        f1, f2 = st.columns([3, 1])
        phrase = f1.text_input("Search the low-star reviews (exact phrase, Atlas Search)", value="new formula")
        yr = f2.selectbox("Year", [2022, 2019] if grp == "famous" else [2022, 2019, 2023], key=f"yr_{grp}")
        hits = search(bk, phrase, int(yr), grp) if phrase.strip() else []
        if not hits:
            st.caption(f"No low-star {bname} reviews in {yr} contain “{phrase}”.")
        for hit in hits:
            snip = " … ".join("".join(f"<mark>{t['value']}</mark>" if t["type"] == "hit" else t["value"] for t in hl["texts"])
                              for hl in (hit.get("hl") or [])[:2]) or hit["text"][:240]
            st.markdown(f'<div class="quote" style="margin-bottom:8px"><span class="stars">{star_str(hit["rating"])}</span> '
                        f'<b>{hit.get("title") or ""}</b><br>{snip}</div>', unsafe_allow_html=True)

# ================================================================== WHY
with t_why:
    wgrp = group_picker("why_group")
    mix = mix_all(wgrp)
    w = mix.pivot_table(index=["brand_key", "complaint"], columns="year", values="share").reset_index()
    w.columns = ["brand_key", "complaint", "s2019", "s2022"]      # string names for Altair
    w["change"] = 100 * (w.s2022 - w.s2019)
    w["brand"] = w.brand_key.map(key_to_name)
    w["label"] = w.change.map(lambda v: f"{v:+.0f}")
    brand_order = (w[w.complaint != "Other"].groupby("brand").change.max().sort_values(ascending=False).index.tolist())

    with st.container(border=True):
        card_title("The complaint map", "Change in each complaint's share of a brand's low-star reviews, 2019 → 2022 "
                   "(percentage points; red = grew, blue = shrank)")
        heat = alt.Chart(w).mark_rect(cornerRadius=4, stroke="#ffffff", strokeWidth=2).encode(
            x=alt.X("complaint:N", sort=[LABEL_NAMES[l] for l in LABELS], title=None,
                    axis=alt.Axis(orient="top", labelAngle=0, labelFontWeight=600, labelLimit=140, labelOverlap=False)),
            y=alt.Y("brand:N", sort=brand_order, title=None, axis=alt.Axis(labelFontWeight=500, labelLimit=200)),
            color=alt.Color("change:Q", title="pts", scale=alt.Scale(domain=[-40, 0, 40], range=[BLUE, MID, RED], clamp=True),
                            legend=alt.Legend(orient="right", gradientLength=220)),
            tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("complaint:N", title="Complaint"),
                     alt.Tooltip("s2019:Q", title="2019 share", format=".0%"), alt.Tooltip("s2022:Q", title="2022 share", format=".0%"),
                     alt.Tooltip("change:Q", title="Change (pts)", format="+.0f")])
        txt = alt.Chart(w).mark_text(fontSize=12, fontWeight=600).encode(
            x=alt.X("complaint:N", sort=[LABEL_NAMES[l] for l in LABELS]), y=alt.Y("brand:N", sort=brand_order),
            text="label:N",
            color=alt.condition("abs(datum.change) >= 25", alt.value("#ffffff"), alt.value(INK)))
        st.altair_chart(style(heat + txt, 40 * w.brand.nunique() + 30), use_container_width=True)
        if wgrp == "flagged":
            st.markdown('<div class="insight">Three different stories: <b>"it doesn\'t work"</b> for the nail and lash '
                        'brands (BTYMS, LKE, TecUnite), a <b>formula change</b> at Irish Spring and Clean & Clear, and a '
                        '<b>packaging</b> problem at Alba Botanica (spray sunscreens that would not spray). Skin reactions '
                        'mostly went <i>down</i>.</div>', unsafe_allow_html=True)
        else:
            top3 = w[w.complaint != "Other"].nlargest(3, "change")
            st.markdown('<div class="insight">The big brands\' biggest moves: ' + '; '.join(
                f'<b>{r.brand}</b> {r.complaint.lower()} {r.change:+.0f} pts' for r in top3.itertuples()) +
                '. Compare with the slipping brands to see which problems are brand-specific.</div>',
                unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(w.pivot(index="brand", columns="complaint", values="change").round(0), use_container_width=True)

    a, b = st.columns([1, 1])
    with a, st.container(border=True):
        n_b = mix.brand_key.nunique()
        card_title(f"All {n_b} brands together", f"Claude labels, {50 * n_b:,} low-star reviews per year")
        tot = mix.groupby(["year", "complaint"]).n.sum().reset_index()
        tot["share"] = tot.n / tot.groupby("year").n.transform("sum")
        ch = alt.Chart(tot).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("complaint:N", sort=[LABEL_NAMES[l] for l in LABELS], title=None),
            yOffset=alt.YOffset("year:N"),
            x=alt.X("share:Q", title=None, axis=alt.Axis(format="%")),
            color=alt.Color("year:N", scale=alt.Scale(domain=[2019, 2022], range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("complaint:N"), alt.Tooltip("year:N"), alt.Tooltip("share:Q", format=".1%")])
        st.altair_chart(style(ch, 330), use_container_width=True)

    with b, st.container(border=True):
        card_title("Same story in every low-star review", "Atlas Search over every 2019 and 2022 low-star review of these brands: mentions per 100")
        theme = st.selectbox("Theme", list(THEMES), index=0)
        tr = theme_rates(wgrp)
        t = tr[tr.theme == theme].copy()
        t["brand"] = t.brand_key.map(key_to_name)
        t["year"] = t.year.astype(str)
        tw = t.pivot(index="brand", columns="year", values="per100").reset_index()
        order = tw.sort_values("2022", ascending=False).brand.tolist()
        yb = alt.Y("brand:N", sort=order, title=None, axis=alt.Axis(labelLimit=200))
        rule = alt.Chart(tw).mark_rule(color="#c2c2c2", strokeWidth=2).encode(y=yb, x="2019:Q", x2="2022:Q")
        dots = alt.Chart(t).mark_point(filled=True, size=110, opacity=1).encode(
            y=yb, x=alt.X("per100:Q", title="mentions per 100 low-star reviews"),
            color=alt.Color("year:N", scale=alt.Scale(domain=["2019", "2022"], range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("brand:N"), alt.Tooltip("year:N"), alt.Tooltip("per100:Q", title="per 100", format=".1f")])
        st.altair_chart(style(rule + dots, 300), use_container_width=True)
        st.caption("Two independent methods (Claude reading 1,100 reviews; keyword search over 10,325) agree on the "
                   "brands and causes. Search counts were checked against a DuckDB regex (+6% / −1.5%).")

# ================================================================== DID IT MATTER
with t_matter:
    pts = outcome_points()
    pts["flagged"] = pts.brand_key.isin(names.values())
    og = outcome_groups()
    allrow = og[og.complaint_rise_group == "all"].iloc[0]

    k = st.columns(4)
    kpi(k[0], "259", "brands with ≥ 1,000 reviews in 2019 and 2022")
    kpi(k[1], f"{allrow.corr_same_window:+.2f}", "correlation with share change in the same period: none")
    kpi(k[2], f"{allrow.corr_next_yr:+.2f}", f"correlation with share change the year after (t = {allrow.t_next_yr:.2f})")
    kpi(k[3], "≈ 3%", "of the share change explained: real, but small")
    st.write("")

    a, b = st.columns([1.35, 1])
    with a, st.container(border=True):
        card_title("Complaints rose, then share fell", "Each dot is a brand. x = how much faster its complaints rose than "
                   "the category (2019 → 2022); y = change in its share of category reviews the year after (2022 → 2023)")
        p = pts[pts.share_next.between(-90, 150)]
        base = alt.Chart(p)
        ctx = base.transform_filter("!datum.flagged").mark_circle(size=42, color=GRAY, opacity=0.55).encode(
            x=alt.X("rise:Q", title="complaint rise beyond category (pts)"),
            y=alt.Y("share_next:Q", title="share change next year (%)"),
            tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("rise:Q", format="+.1f", title="Rise (pts)"),
                     alt.Tooltip("share_next:Q", format="+.0f", title="Share change (%)")])
        hi = base.transform_filter("datum.flagged").mark_circle(size=95, color=BLUE, opacity=1, stroke="#fff", strokeWidth=1.5).encode(
            x="rise:Q", y="share_next:Q",
            tooltip=[alt.Tooltip("brand:N", title="Brand"), alt.Tooltip("rise:Q", format="+.1f", title="Rise (pts)"),
                     alt.Tooltip("share_next:Q", format="+.0f", title="Share change (%)")])
        # Label only the flagged brands that stand apart; the cluster near (10, -20) keeps tooltips
        p = p.assign(show=p.flagged & ((p.share_next >= 0) | (p.share_next <= -40) | (p.rise >= 15)))
        base = alt.Chart(p)
        lab = base.transform_filter("datum.show").mark_text(align="left", dx=8, fontSize=11.5, color=INK).encode(
            x="rise:Q", y="share_next:Q", text="brand:N")
        fit = base.transform_regression("rise", "share_next").mark_line(color=ORANGE, strokeWidth=2.4, strokeDash=[6, 3]).encode(
            x="rise:Q", y="share_next:Q")
        zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#c2c2c2").encode(y="y:Q")
        st.altair_chart(style(zero + ctx + fit + hi + lab, 420), use_container_width=True)
        off = len(pts) - len(p)
        st.caption("Blue = the flagged brands (hover the unlabeled ones near +10, −25: Irish Spring, Clean & Clear, "
                   "Alba Botanica, CRYSTAL, IMethod, EAONE). Dashed orange = linear fit across all brands. "
                   "TecUnite is not here: under 1,000 reviews in 2022."
                   + (f" {off} extreme brands (share change outside −90% to +150%) are off the chart." if off else ""))

    with b, st.container(border=True):
        card_title("By how much complaints rose", "Median change in share of reviews, by quarter of complaint rise")
        g = og[og.complaint_rise_group != "all"].copy()
        g["group"] = ["Lowest rise", "2nd", "3rd", "Highest rise"]
        gl = g.melt(id_vars=["group", "rise_pts"], value_vars=["median_share_chg_19_22_pct", "median_share_chg_22_23_pct"],
                    var_name="window", value_name="change")
        gl["window"] = gl.window.map({"median_share_chg_19_22_pct": "Same period (2019→22)",
                                      "median_share_chg_22_23_pct": "Year after (2022→23)"})
        ch = alt.Chart(gl).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("group:N", sort=["Lowest rise", "2nd", "3rd", "Highest rise"], title=None, axis=alt.Axis(labelAngle=0)),
            xOffset="window:N",
            y=alt.Y("change:Q", title="median share change (%)"),
            color=alt.Color("window:N", scale=alt.Scale(range=[GRAY, BLUE]), legend=alt.Legend(title=None)),
            tooltip=[alt.Tooltip("group:N"), alt.Tooltip("rise_pts:N", title="Rise (pts)"), alt.Tooltip("window:N"),
                     alt.Tooltip("change:Q", format=".1f", title="Median change (%)")])
        st.altair_chart(style(ch, 330), use_container_width=True)
        st.markdown('<div class="insight">Every group lost share, because small new brands kept entering. But the year '
                    'after, brands whose complaints rose most lost <b>about twice as much</b> (−20% to −23% vs −9% to −11%).'
                    '</div>', unsafe_allow_html=True)
        with st.expander("Table view"):
            st.dataframe(og, hide_index=True, use_container_width=True)

# ================================================================== LIVE
with t_live:
    st.markdown('<div class="card-sub"><code>mongo/stream_publish.py</code> replays the flagged brands\' 2023 reviews, '
                'in time order, into Pub/Sub; <code>mongo/stream_subscribe.py</code> writes them to Atlas in half-second batches. '
                'This tab re-reads Atlas every 2 seconds.</div>', unsafe_allow_html=True)

    @st.fragment(run_every="2s")
    def live_panel():
        db = mongo()
        rows = list(db["live_brand_stats"].find())
        n_live = sum(r.get("n") or 0 for r in rows)
        last = max((r["last_review_ts"] for r in rows if r.get("last_review_ts")), default=None)
        k = st.columns(3)
        kpi(k[0], f"{n_live:,}", "2023 reviews received (of 7,584 in a full replay)")
        kpi(k[1], f"{last:%b %d, %Y}" if last else "—", "the feed has reached")
        low = sum(r.get("n_low") or 0 for r in rows)
        kpi(k[2], f"{100 * low / n_live:.1f}%" if n_live else "—", "of them are 1–2 stars")
        st.progress(min(n_live / 7584, 1.0))

        a, b = st.columns([1.3, 1])
        with a, st.container(border=True):
            card_title("2023 so far vs 2022", "Share of 1–2 star reviews per brand; updates as reviews arrive")
            df = pd.DataFrame([{"Brand": r["brand_name"], "2022": r["rate_2022"], "2023 so far": r["rate"], "n": r.get("n") or 0}
                               for r in rows if r.get("rate") is not None])
            if df.empty:
                st.info("No live reviews yet. Start the subscriber, then the publisher.")
            else:
                long = df.melt(id_vars=["Brand", "n"], value_vars=["2022", "2023 so far"], var_name="year", value_name="rate")
                order = df.sort_values("2023 so far", ascending=False).Brand.tolist()
                yb = alt.Y("Brand:N", sort=order, title=None, axis=alt.Axis(labelLimit=200))
                rule = alt.Chart(df).mark_rule(color="#c2c2c2", strokeWidth=2).encode(y=yb, x="2022:Q", x2="2023 so far:Q")
                dots = alt.Chart(long).mark_point(filled=True, size=120, opacity=1).encode(
                    y=yb, x=alt.X("rate:Q", title=None, axis=alt.Axis(format="%")),
                    color=alt.Color("year:N", scale=alt.Scale(domain=["2022", "2023 so far"], range=[GRAY, BLUE]),
                                    legend=alt.Legend(title=None)),
                    tooltip=[alt.Tooltip("Brand:N"), alt.Tooltip("year:N"), alt.Tooltip("rate:Q", format=".1%"),
                             alt.Tooltip("n:Q", title="2023 reviews", format=",")])
                st.altair_chart(style(rule + dots, 360), use_container_width=True)
        with b, st.container(border=True):
            card_title("Just arrived", "The latest reviews written to Atlas")
            for r in db["live_reviews"].find({}, {"brand_name": 1, "rating": 1, "title": 1, "review_ts": 1}).sort("received_at", -1).limit(7):
                st.markdown(f'<div class="quote" style="margin-bottom:7px;padding:9px 13px"><span class="stars">'
                            f'{star_str(r["rating"])}</span> <b>{r["brand_name"]}</b> · {r["review_ts"]:%b %d, %Y}<br>'
                            f'{(r.get("title") or "")[:90]}</div>', unsafe_allow_html=True)

    live_panel()

st.caption("Repo: github.com/BesteKarnibat/beauty-brand-complaint-trends · Every number has a second-engine check in the "
           "repo (Spark vs DuckDB, SQL vs MQL, Atlas Search vs regex).")
