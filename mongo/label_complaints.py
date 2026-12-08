"""Label low-star reviews with one complaint type using Claude, and store the labels in Atlas.

Follows .claude/skills/review-complaint-labeling/SKILL.md.

Sample: for each of the 11 flagged brands and each of 2019 and 2022, the first 50 low-star
reviews (rating <= 2, text >= 20 characters) in _id order, from beauty.reviews.
11 brands x 2 years x 50 = 1,100 reviews. _id starts with the hashed user id, so this order is
effectively random but repeatable.

Only the review title and text are sent to the model (no user id, brand or product).
Output: beauty.complaint_label, one document per review:
    _id (= review key), brand_key, year, rating, label, confidence, evidence, model, labeled_at

Usage (repo root):
    .venv/bin/python mongo/label_complaints.py --test 10   # 10 live calls, prints labels + cost estimate
    .venv/bin/python mongo/label_complaints.py --run       # submits the 1,100 as one Message Batch (50% price)
    .venv/bin/python mongo/label_complaints.py --collect   # waits for the batch, stores labels, prints checks
Credentials: `ant auth login`, or ANTHROPIC_API_KEY in the environment or in .env.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request
from pymongo import MongoClient

MODEL = "claude-opus-5-5"
EFFORT = "low"            # short classification task
PER_BRAND_YEAR = 50
YEARS = [2019, 2022]
BATCH_ID_FILE = "local/labels/batch_id.txt"
# Opus 5.5 list prices, $ per million tokens (batch = half)
PRICE_IN, PRICE_OUT = 4.00, 20.00

LABELS = ["irritation", "formula_change", "packaging_leak", "smell_texture",
          "not_effective", "fake_or_wrong", "other"]

SYSTEM = """You label Amazon beauty product reviews with the single main complaint the reviewer has.

Labels (pick exactly one):
- irritation: rash, burning, breakout, itching, allergic reaction, any harm to skin, scalp or body
- formula_change: the product changed ("new formula", "they changed it", "not the same as before")
- packaging_leak: leaked, broken, pump or cap failed, arrived damaged or spilled
- smell_texture: bad or changed smell, greasy, sticky, gritty, wrong color or texture
- not_effective: does not work, no results, does not last, too weak
- fake_or_wrong: counterfeit, expired, wrong item, used, missing parts
- other: shipping, price, seller, customer service, or no clear complaint

Rules:
- Label only from the review text. Do not guess from the brand or product type.
- If two labels fit, pick the one the reviewer complains about most.
- If unsure, use "other" and a low confidence.
- confidence is a number from 0 to 1.
- evidence is a short quote copied from the review, under 15 words."""

SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": LABELS},
        "confidence": {"type": "number"},
        "evidence": {"type": "string"},
    },
    "required": ["label", "confidence", "evidence"],
    "additionalProperties": False,
}


def env_value(name):
    if os.environ.get(name):
        return os.environ[name]
    for line in open(".env"):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip("'\"") or None
    return None


def db():
    return MongoClient(env_value("MONGODB_URI"), serverSelectionTimeoutMS=15000)["beauty"]


def claude():
    key = env_value("ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def sample(reviews):
    brands = sorted(reviews.distinct("brand_key"))
    out = []
    for b in brands:
        for y in YEARS:
            out += list(reviews.find(
                {"brand_key": b, "year": y, "rating": {"$lte": 2}, "text_len": {"$gte": 20}},
                {"_id": 1, "brand_key": 1, "year": 1, "rating": 1, "title": 1, "text": 1},
            ).sort("_id", 1).limit(PER_BRAND_YEAR))
    return out


def params(doc):
    review = f"Title: {doc.get('title') or ''}\n\nReview: {doc['text']}"
    return dict(model=MODEL, max_tokens=2048, system=SYSTEM,
                output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": review}])


def parse(message):
    if message.stop_reason == "refusal":
        return None, "refusal"
    text = next((b.text for b in message.content if b.type == "text"), None)
    if text is None:
        return None, f"no text ({message.stop_reason})"
    d = json.loads(text)
    d["confidence"] = max(0.0, min(1.0, float(d["confidence"])))
    return d, None


def label_doc(doc, d, batch_id=None):
    return {"_id": doc["_id"], "brand_key": doc["brand_key"], "year": doc["year"], "rating": doc["rating"],
            "label": d["label"], "confidence": d["confidence"], "evidence": d["evidence"][:200],
            "model": MODEL, "effort": EFFORT, "batch_id": batch_id,
            "labeled_at": datetime.now(timezone.utc)}


def cost(n_in, n_out, batch):
    c = (n_in * PRICE_IN + n_out * PRICE_OUT) / 1e6
    return c / 2 if batch else c


def test(n):
    docs = sample(db()["reviews"])[::max(1, 1100 // n)][:n]
    client, n_in, n_out = claude(), 0, 0
    for doc in docs:
        m = client.messages.create(**params(doc))
        n_in += m.usage.input_tokens; n_out += m.usage.output_tokens
        d, err = parse(m)
        print(f"{doc['brand_key']:16s} {doc['year']} {doc['rating']:.0f}* -> "
              f"{err or d['label']:15s} {'' if err else round(d['confidence'], 2)}  {'' if err else d['evidence'][:60]}")
    per = (n_in / len(docs), n_out / len(docs))
    print(f"\navg tokens per review: {per[0]:.0f} in, {per[1]:.0f} out")
    print(f"this test cost: ${cost(n_in, n_out, False):.3f}")
    print(f"estimate for 1,100 as a batch: ${cost(per[0] * 1100, per[1] * 1100, True):.2f}")


def run():
    docs = sample(db()["reviews"])
    assert len(docs) == 1100, len(docs)
    # custom_id must be <= 64 chars of [a-zA-Z0-9_-]; keep a map back to the review key
    os.makedirs(os.path.dirname(BATCH_ID_FILE), exist_ok=True)
    ids = {f"r{i:04d}": doc["_id"] for i, doc in enumerate(docs)}
    batch = claude().messages.batches.create(requests=[
        Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params(doc)))
        for cid, doc in zip(ids, docs)])
    open(BATCH_ID_FILE, "w").write(batch.id)
    json.dump(ids, open("local/labels/custom_ids.json", "w"))
    print(f"submitted batch {batch.id} with {len(docs)} requests; status {batch.processing_status}")


def collect():
    client, d = claude(), db()
    batch_id = open(BATCH_ID_FILE).read().strip()
    ids = json.load(open("local/labels/custom_ids.json"))
    while (b := client.messages.batches.retrieve(batch_id)).processing_status != "ended":
        print(f"{b.processing_status}: {b.request_counts.processing} processing, "
              f"{b.request_counts.succeeded} done", flush=True)
        time.sleep(30)
    docs = {doc["_id"]: doc for doc in d["reviews"].find({"_id": {"$in": list(ids.values())}})}
    labels, problems, n_in, n_out = [], [], 0, 0
    for r in client.messages.batches.results(batch_id):
        doc = docs[ids[r.custom_id]]
        if r.result.type != "succeeded":
            problems.append((r.custom_id, r.result.type)); continue
        m = r.result.message
        n_in += m.usage.input_tokens; n_out += m.usage.output_tokens
        parsed, err = parse(m)
        if err:
            problems.append((r.custom_id, err)); continue
        labels.append(label_doc(doc, parsed, batch_id))
    col = d["complaint_label"]
    col.drop()
    if labels:
        col.insert_many(labels)
    col.create_index([("brand_key", 1), ("year", 1), ("label", 1)])

    n = col.count_documents({})
    print(f"\nlabeled {n} of {len(ids)}; problems: {len(problems)} {problems[:5]}")
    print(f"tokens: {n_in:,} in, {n_out:,} out; batch cost ~ ${cost(n_in, n_out, True):.2f}")
    print("label mix:", {x["_id"]: x["n"] for x in col.aggregate(
        [{"$group": {"_id": "$label", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}])})
    checks = [
        ("labels stored = 1,100 sampled reviews", n == len(ids) == 1100, n),
        ("every label is one of the 7", col.count_documents({"label": {"$nin": LABELS}}) == 0, "ok"),
        ("every labeled review exists in beauty.reviews and is low-star",
         sum(1 for x in col.find({}, {"_id": 1}) if x["_id"] in docs and docs[x["_id"]]["rating"] <= 2) == n, n),
    ]
    print("=== CHECKS ===")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--test", type=int, metavar="N")
    g.add_argument("--run", action="store_true")
    g.add_argument("--collect", action="store_true")
    a = ap.parse_args()
    test(a.test) if a.test else run() if a.run else collect()
