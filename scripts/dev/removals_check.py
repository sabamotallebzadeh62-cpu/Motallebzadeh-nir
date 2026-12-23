import csv

from score import a, base, c, jl

texts = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}
with open("results/dev_per_sentence_2026-12-23.csv") as fh:
    scores = list(csv.DictReader(fh))
for i, row in c.items():
    old = {t["triple_id"]: t for t in a[i]["triples"]}
    kept = {t["triple_id"] for t in row["verified_triples"]}
    assert kept <= set(old), f"not a subset: {i}"
    for tid, t in old.items():
        quote = t.get("evidence")
        found = bool(quote) and quote in texts[i]
        if tid not in kept or not found:
            print(i, tid, "removed_by_C:", tid not in kept, "A_quote_found:", found)
    if set(old) - kept:
        for s in scores:
            if s["sentence_id"] == i and s["method"] in ("A", "C"):
                print("  ", s["method"], "P", s["P"], "R", s["R"], "F1", s["F1"])
print("subset check passed")
