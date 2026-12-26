import csv
import json
import subprocess
from pathlib import Path

from metrics import macro, scores
from score import A, B, base, jl, key, unique
from score import gold as references
from scorer_check import check_case
from usage import attempts, known_usage


def raw(runs):
    rows = []
    for run in runs:
        for r in jl(f"data/logs/{run}/extraction_raw.jsonl"):
            rows.append(r | {"run_id": run})
    return unique(rows, "document_id")


inputs = unique(jl(base + "inputs.jsonl"), "id")
spec = "a0321e6:configs/data-manifest.json"
manifest = json.loads(subprocess.check_output(["git", "show", spec], text=True))
groups = {x["id"]: x["group_id"] for x in manifest["items"] if x["split"] == "dev"}
assert set(groups) == set(inputs), "manifest does not match the dev sentences"
data = {"A": raw(A), "B": raw(B), "C": unique(jl("data/dev_run/C.jsonl"), "document_id")}
names = sorted({r["ontology"] for r in inputs.values()})
assert len(inputs) == 30 and len(names) == 5
for n in names:
    assert sum(r["ontology"] == n for r in inputs.values()) == 6, n

rows, summary = [], []
for m, res in data.items():
    assert set(res) == set(inputs), f"missing or extra sentences: {m}"
    cases = []
    for n in names:
        cases += jl(f"data/dev_run/official/{m}/cases_{n.removeprefix('ont_')}.jsonl")
    cases = unique(cases, "id")
    assert set(cases) == set(inputs), f"official cases incomplete: {m}"
    mine = []
    for i, src in inputs.items():
        row, case = res[i], cases[i]
        field = "verified_triples" if m == "C" else "triples"
        check_case(case, src["text"], references[i], row.get(field) or [])
        gold = {key(*t) for t in case["gt_triples"]}
        pred = {key(*t) for t in case["filtered_llm_triples"]}
        hit = len(gold & pred)
        precision, recall, f1 = scores(hit, len(pred), len(gold))
        for name, value in [("precision", precision), ("recall", recall), ("f1", f1)]:
            assert abs(value - float(case[name])) <= 0.0051, (m, i, name)
        if m == "C":
            assert row["a_run_id"] == data["A"][i]["run_id"], f"wrong parent A run: {i}"
        own = known_usage(row)
        first = known_usage(data["A"][i]) if m == "C" else (0, 0, 0)
        run_id = row["a_run_id"] if m == "C" else row["run_id"]
        group = groups[i]
        mine.append(
            {
                "method": m,
                "repeat": 1,
                "sentence_id": i,
                "ontology": src["ontology"],
                "group": group,
                "source_run_id": run_id,
                "status": row["status"],
                "P": precision,
                "R": recall,
                "F1": f1,
                "matched": len(gold & pred),
                "predicted": len(pred),
                "gold": len(gold),
                "in_known": own[0] + first[0],
                "out_known": own[1] + first[1],
                "unknown_attempts": own[2] + first[2],
                "attempted_calls": len(attempts(row))
                + (len(attempts(data["A"][i])) if m == "C" else 0),
                "spend_in": own[0],
                "spend_out": own[1],
            }
        )
    rows += mine
    s = {"method": m, "rows": len(mine), "failed": sum(r["status"] != "ok" for r in mine)}
    s.update({k: round(v, 4) for k, v in zip(("P", "R", "F1"), macro(mine), strict=True)})
    for col in (
        "in_known",
        "out_known",
        "unknown_attempts",
        "attempted_calls",
        "spend_in",
        "spend_out",
    ):
        s[col] = sum(r[col] for r in mine)
    s["avg_total_known"] = round((s["in_known"] + s["out_known"]) / 30, 1)
    summary.append(s)

out = Path("results/dev-v1")
out.mkdir(parents=True, exist_ok=True)
for name, table in [("rows.csv", rows), ("table.csv", summary)]:
    with (out / name).open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
for s in summary:
    print(json.dumps(s))
print("rows:", len(rows), "groups:", sorted({str(r["group"]) for r in rows})[:5])
print("project spend (A once):", sum(s["spend_in"] + s["spend_out"] for s in summary))
