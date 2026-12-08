"""Hand-check of the Claude complaint labels (the check in review-complaint-labeling/SKILL.md).

  .venv/bin/python mongo/hand_check.py --export   # writes local/labels/hand_check.csv (150 reviews)
  # open the CSV, fill the `hand_label` column with one of the 7 labels, save it
  .venv/bin/python mongo/hand_check.py --score    # agreement with Claude, overall and per label

The CSV holds review text, so it stays in local/ (git-ignored). The sample is 150 labeled
reviews spread over all brands and both years (every 7th label in _id order), and the
Claude label is NOT in the file, so the hand label is blind.
"""
import csv
import sys
from collections import Counter

from pymongo import MongoClient

LABELS = ["irritation", "formula_change", "packaging_leak", "smell_texture",
          "not_effective", "fake_or_wrong", "other"]
PATH = "local/labels/hand_check.csv"

uri = next(l for l in open(".env") if l.startswith("MONGODB_URI=")).split("=", 1)[1].strip().strip("'\"")
db = MongoClient(uri)["beauty"]

if "--export" in sys.argv:
    ids = [d["_id"] for d in db["complaint_label"].find({}, {"_id": 1}).sort("_id", 1)][::7][:150]
    reviews = {d["_id"]: d for d in db["reviews"].find({"_id": {"$in": ids}}, {"title": 1, "text": 1, "rating": 1})}
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["n", "review_key", "rating", "title", "text", "hand_label"])
        for i, k in enumerate(ids, 1):
            r = reviews[k]
            w.writerow([i, k, r["rating"], r.get("title") or "", r["text"], ""])
    print(f"wrote {len(ids)} reviews to {PATH}")
    print("labels to use:", ", ".join(LABELS))

elif "--score" in sys.argv:
    rows = [r for r in csv.DictReader(open(PATH, encoding="utf-8")) if r["hand_label"].strip()]
    bad = [r["n"] for r in rows if r["hand_label"].strip() not in LABELS]
    if bad:
        sys.exit(f"rows with a label not in the list: {bad[:10]}")
    claude = {d["_id"]: d["label"] for d in db["complaint_label"].find(
        {"_id": {"$in": [r["review_key"] for r in rows]}}, {"label": 1})}
    pairs = [(r["hand_label"].strip(), claude[r["review_key"]]) for r in rows]
    agree = sum(h == c for h, c in pairs)
    print(f"hand-labeled: {len(pairs)}   agreement with Claude: {agree}/{len(pairs)} = {100 * agree / len(pairs):.0f}%\n")
    print(f"{'label':16s} {'hand n':>7s} {'agree':>7s}  most common Claude label when they differ")
    for l in LABELS:
        mine = [(h, c) for h, c in pairs if h == l]
        if not mine:
            continue
        diff = Counter(c for h, c in mine if c != h).most_common(1)
        print(f"{l:16s} {len(mine):7d} {100 * sum(h == c for h, c in mine) / len(mine):6.0f}%  "
              f"{diff[0][0] + ' (' + str(diff[0][1]) + ')' if diff else '-'}")
    # Cohen's kappa: agreement beyond chance
    n = len(pairs); ph = Counter(h for h, _ in pairs); pc = Counter(c for _, c in pairs)
    pe = sum(ph[l] * pc[l] for l in LABELS) / n ** 2
    print(f"\nCohen's kappa: {(agree / n - pe) / (1 - pe):.2f}  (0.6-0.8 = substantial, > 0.8 = almost perfect)")
else:
    sys.exit(__doc__)
