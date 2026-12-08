"""Query 04: what did people complain about, per flagged brand, 2019 vs 2022? (MQL on Atlas)

Reads beauty.complaint_label (Claude labels on 50 low-star reviews per brand per year; see
mongo/label_complaints.py) and prints, for each brand, the share of each complaint type in
2019 and 2022, the biggest riser, and the same mix for all 11 brands together.

Usage (repo root):  .venv/bin/python mongo/q04_complaint_mix.py
"""
from pymongo import MongoClient

LABELS = ["irritation", "formula_change", "packaging_leak", "smell_texture",
          "not_effective", "fake_or_wrong", "other"]
SHORT = {"irritation": "irrit", "formula_change": "formula", "packaging_leak": "pack",
         "smell_texture": "smell", "not_effective": "no_eff", "fake_or_wrong": "fake", "other": "other"}

uri = next(l for l in open(".env") if l.startswith("MONGODB_URI=")).split("=", 1)[1].strip().strip("'\"")
db = MongoClient(uri)["beauty"]

# The MQL query: count labels per brand x year x label, then the total per brand x year.
PIPELINE = [
    {"$group": {"_id": {"brand": "$brand_key", "year": "$year", "label": "$label"}, "n": {"$sum": 1}}},
    {"$group": {"_id": {"brand": "$_id.brand", "year": "$_id.year"},
                "total": {"$sum": "$n"},
                "labels": {"$push": {"label": "$_id.label", "n": "$n"}}}},
    {"$lookup": {"from": "reviews", "let": {"b": "$_id.brand"}, "as": "name",
                 "pipeline": [{"$match": {"$expr": {"$eq": ["$brand_key", "$$b"]}}},
                              {"$limit": 1}, {"$project": {"_id": 0, "brand_name": 1}}]}},
    {"$sort": {"_id.brand": 1, "_id.year": 1}},
]
rows = list(db["complaint_label"].aggregate(PIPELINE))

mix = {}   # (brand, year) -> {label: share}
names = {}
for r in rows:
    b, y = r["_id"]["brand"], r["_id"]["year"]
    names[b] = r["name"][0]["brand_name"] if r["name"] else b
    mix[(b, y)] = {x["label"]: x["n"] / r["total"] for x in r["labels"]}

def line(label, m):
    return f"{label:22s}" + "".join(f"{100 * m.get(l, 0):7.0f}%" for l in LABELS)

header = f"{'':22s}" + "".join(f"{SHORT[l]:>8s}" for l in LABELS)
print("Share of low-star reviews by complaint type (50 labeled reviews per brand-year)\n")
print(header)
for b in sorted(names, key=lambda k: names[k].lower()):
    m19, m22 = mix.get((b, 2019), {}), mix.get((b, 2022), {})
    rise = max(LABELS, key=lambda l: m22.get(l, 0) - m19.get(l, 0))
    print(line(f"{names[b][:16]} 2019", m19))
    print(line(f"{'':16s} 2022", m22) + f"   biggest rise: {rise} "
          f"(+{100 * (m22.get(rise, 0) - m19.get(rise, 0)):.0f} pts)")

# All brands together (each brand-year has the same 50 reviews, so a plain count is fair)
tot = {}
for r in db["complaint_label"].aggregate([
        {"$group": {"_id": {"year": "$year", "label": "$label"}, "n": {"$sum": 1}}}]):
    tot.setdefault(r["_id"]["year"], {})[r["_id"]["label"]] = r["n"]
print("\n" + header)
for y in sorted(tot):
    n = sum(tot[y].values())
    print(line(f"ALL 11 BRANDS {y} (n={n})", {l: v / n for l, v in tot[y].items()}))
