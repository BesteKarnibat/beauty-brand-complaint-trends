"""Query 05: how often do low-star reviews mention specific problems, 2019 vs 2022? (Atlas Search)

Searches ALL low-star reviews (rating <= 2) of the 11 flagged brands in beauty.reviews, not just
the 1,100 Claude labeled, for four complaint themes. Each theme is a set of phrases; a review
counts once per theme if any phrase matches its title or text. Atlas Search uses the English
analyzer, so "leak" also matches "leaked", "leaking", "leaks".

Prints, per theme and brand: matching reviews per 100 low-star reviews in 2019 and 2022, and one
highlighted example from 2022 for the biggest risers. Then a check: the "formula" theme counted a
second way, with a regular expression in DuckDB over the same export file.

Usage (repo root):  .venv/bin/python mongo/q05_search_phrases.py
Result (Dec 8, 2026): formula mentions 0.6 -> 1.9 per 100 low-star reviews (Irish Spring 1.5 -> 10.4,
Clean & Clear 0.8 -> 9.2, CRYSTAL 1.1 -> 4.3); Alba Botanica sprayer 5.5 -> 31.2. Checks: formula
152 vs 143 (+6%), leak 267 vs 271 (-1.5%), Atlas Search vs DuckDB regex. Runs in ~3 s.
"""
import duckdb
from pymongo import MongoClient

THEMES = {
    # No phrases made mostly of stop words: the English analyzer drops "not", "the" etc., so
    # "not the same" would match every review containing "same".
    "formula": ["new formula", "changed the formula", "formula changed", "reformulated"],
    "leak": ["leak", "broken pump", "arrived broken", "spilled"],
    # Added after the Claude labels (query 04) showed Alba Botanica packaging complaints rising
    # while "leak" fell: they were spray sunscreens that would not spray.
    "sprayer": ["sprayer", "nozzle", "won't spray", "doesn't spray", "will not spray", "does not spray"],
    "skin": ["rash", "burning", "broke out", "breakout", "allergic reaction", "itchy"],
    "fake": ["fake", "counterfeit", "expired", "knock off"],
}
YEARS = [2019, 2022]

uri = next(l for l in open(".env") if l.startswith("MONGODB_URI=")).split("=", 1)[1].strip().strip("'\"")
col = MongoClient(uri)["beauty"]["reviews"]


def search(phrases, extra_filter=None):
    """$search stage: any phrase in title/text, low-star, 2019 or 2022."""
    filt = [{"range": {"path": "rating", "lte": 2}}, {"in": {"path": "year", "value": YEARS}}]
    if extra_filter:
        filt.append(extra_filter)
    return {"$search": {"index": "review_text", "compound": {
        "should": [{"phrase": {"query": p, "path": ["title", "text"]}} for p in phrases],
        "minimumShouldMatch": 1, "filter": filt}, "highlight": {"path": ["title", "text"]}}}


# Denominator: low-star reviews per brand-year (plain MQL, uses the brand_key/year index)
low = {(r["_id"]["b"], r["_id"]["y"]): r["n"] for r in col.aggregate([
    {"$match": {"rating": {"$lte": 2}, "year": {"$in": YEARS}}},
    {"$group": {"_id": {"b": "$brand_key", "y": "$year"}, "n": {"$sum": 1}}}])}
names = {r["_id"]: r["name"] for r in col.aggregate([
    {"$group": {"_id": "$brand_key", "name": {"$first": "$brand_name"}}}])}
brands = sorted(names, key=lambda b: names[b].lower())

hits = {}   # theme -> {(brand, year): n}
for theme, phrases in THEMES.items():
    hits[theme] = {(r["_id"]["b"], r["_id"]["y"]): r["n"] for r in col.aggregate([
        search(phrases), {"$group": {"_id": {"b": "$brand_key", "y": "$year"}, "n": {"$sum": 1}}}])}

print("Low-star reviews mentioning each theme, per 100 low-star reviews (all low-star reviews, 2019 vs 2022)\n")
print(f"{'brand':18s} {'low-star 19/22':>15s}" + "".join(f"{t:>16s}" for t in THEMES))
risers = []
for b in brands:
    n19, n22 = low.get((b, 2019), 0), low.get((b, 2022), 0)
    cells = []
    for t in THEMES:
        r19 = 100 * hits[t].get((b, 2019), 0) / n19 if n19 else 0
        r22 = 100 * hits[t].get((b, 2022), 0) / n22 if n22 else 0
        cells.append(f"{r19:6.1f} -> {r22:5.1f}")
        if hits[t].get((b, 2022), 0) >= 10:
            risers.append((r22 - r19, t, b))
    print(f"{names[b][:18]:18s} {n19:>7,}/{n22:<7,}" + "".join(f"{c:>16s}" for c in cells))

tot19, tot22 = sum(low[k] for k in low if k[1] == 2019), sum(low[k] for k in low if k[1] == 2022)
print(f"{'ALL 11 BRANDS':18s} {tot19:>7,}/{tot22:<7,}" + "".join(
    f"{100 * sum(v for k, v in hits[t].items() if k[1] == 2019) / tot19:6.1f} -> "
    f"{100 * sum(v for k, v in hits[t].items() if k[1] == 2022) / tot22:5.1f}".rjust(16) for t in THEMES))

print("\nBiggest risers (at least 10 matching reviews in 2022), with a 2022 example:")
for d, t, b in sorted(risers, reverse=True)[:5]:
    ex = next(col.aggregate([search(THEMES[t], {"equals": {"path": "brand_key", "value": b}}),
                             {"$match": {"year": 2022}}, {"$limit": 1},
                             {"$project": {"hl": {"$meta": "searchHighlights"}, "text": 1}}]), None)
    snippet = ""
    if ex and ex.get("hl"):
        parts = ex["hl"][0]["texts"]
        snippet = "".join(f"[{p['value']}]" if p["type"] == "hit" else p["value"] for p in parts)
    print(f"  {names[b]:18s} {t:8s} +{d:4.1f} per 100   \"{snippet.strip()[:110]}\"")

# --- Check: two themes a second way (DuckDB regex over the same export file) ----------------
# Atlas Search: English analyzer (stems words, ignores punctuation and stop words). DuckDB:
# case-insensitive regex on the raw text, with the word forms written out. Small differences
# are expected from that; a large one would mean a bug, as "not the same" was.
REGEX = {
    "formula": r"new formulas?\b|changed (the|their|its|a) formulas?\b|formulas? (changed|change)\b|reformulat",
    "leak": r"\bleak(s|ed|ing|y)?\b|broken pumps?\b|arrived broken|\bspill(s|ed|ing)?\b",
}
print()
for theme, pattern in REGEX.items():
    d = duckdb.sql(f"""
        SELECT COUNT(*) FROM read_json_auto('local/exports/mongo_reviews/part-*.json')
        WHERE rating <= 2 AND year IN (2019, 2022)
          AND regexp_matches(lower(coalesce(title, '') || ' ' || coalesce(text, '')), '{pattern}')
    """).fetchall()[0][0]
    a = sum(hits[theme].values())
    print(f"CHECK {theme:8s} 2019 + 2022: Atlas Search {a} vs DuckDB regex {d} "
          f"({100 * (a - d) / d:+.1f}%) -> {'PASS' if abs(a - d) <= 0.1 * d else 'FAIL'} (within 10%)")
