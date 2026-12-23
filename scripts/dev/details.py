import csv
import json

from score import a, b, base, c, gold, jl, key, onto

texts = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}


def known(row):
    if row["usage_complete"]:
        return row["usage"]["input_tokens"], row["usage"]["output_tokens"], 0
    log = row["attempt_log"]
    tin = sum(x["input_tokens"] or 0 for x in log)
    tout = sum(x["output_tokens"] or 0 for x in log)
    return tin, tout, sum(x["input_tokens"] is None or x["output_tokens"] is None for x in log)


rows, summary = [], []
for name, res, field in [("A", a, "triples"), ("B", b, "triples"), ("C", c, "verified_triples")]:
    mine = []
    for i, ref in gold.items():
        rels = {t["rel"].replace(" ", "_") for t in ref}
        g = {key(t["sub"], t["rel"], t["obj"]) for t in ref}
        p = {
            key(t["subject"], t["predicate"], t["object"])
            for t in res[i].get(field) or []
            if t["predicate"] in rels
        }
        hit = len(g & p)
        precision, recall = (hit / len(p), hit / len(g)) if p else (0, 0)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        tin, tout, unknown = known(res[i])
        if name == "C":
            extra = known(a[i])
            tin, tout, unknown = tin + extra[0], tout + extra[1], unknown + extra[2]
        mine.append([name, i, onto[i], res[i]["status"], precision, recall, f1, tin, tout, unknown])
    rows += mine
    n = len(mine)
    means = []
    for col in (4, 5, 6):
        groups = {}
        for r in mine:
            groups.setdefault(r[2], []).append(r[col])
        means.append(sum(sum(v) / len(v) for v in groups.values()) / len(groups))
    tin, tout = sum(r[7] for r in mine), sum(r[8] for r in mine)
    summary.append(
        [name, f"{sum(r[3] == 'ok' for r in mine)}/{n}"]
        + [round(m, 4) for m in means]
        + [round(tin / n, 1), round(tout / n, 1), round((tin + tout) / n, 1)]
        + [sum(r[9] for r in mine)]
    )

head = ["method", "sentence_id", "ontology", "status", "P", "R", "F1"]
head += ["in_tok_known", "out_tok_known", "unknown_usage_attempts"]
with open("results/dev_per_sentence_2026-12-23.csv", "w", newline="") as fh:
    csv.writer(fh).writerows([head, *rows])
head = ["method", "ok/n", "P", "R", "F1", "in_tok_known", "out_tok_known", "total_tok_known"]
head += ["unknown_usage_attempts"]
with open("results/dev_table_2026-12-23.csv", "w", newline="") as fh:
    csv.writer(fh).writerows([head, *summary])
for row in [head, *summary]:
    print(*row, sep="\t")

print("\nREMOVED BY THE VERIFIER")
for i, row in c.items():
    kept = {t["triple_id"] for t in row["verified_triples"]}
    for t in a[i]["triples"]:
        if t["triple_id"] in kept:
            continue
        d = next(x for x in row["decisions"] if x["triple_id"] == t["triple_id"])
        print("\nID:", i)
        print("TEXT:", texts[i])
        print("TRIPLE:", t["subject"], "|", t["predicate"], "|", t["object"])
        print("DECISION:", d["decision"])
        print("REASON:", d["reason"])
        print("QUOTE:", d["evidence"])
        print("GOLD:", json.dumps(gold[i], ensure_ascii=False))

print("\nFAILED KGGEN SENTENCE")
for r in jl("data/dev_run/kggen.jsonl"):
    if r["status"] == "failed":
        print(r["id"], "calls:", len(r["calls"]), "raw triples:", len(r["raw_triples"]))
        for n, call in enumerate(r["calls"], 1):
            system = call["messages"][0]["content"]
            start = system.find("In adhering to this structure")
            print(n, call.get("finish_reason"), call.get("output_tokens"), system[start:][-300:])
