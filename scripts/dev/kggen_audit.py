import csv
import json
from pathlib import Path

from kggen_adapter import graphs, stage
from kggen_outcome import unknown_usage

REPORTED_TOTAL = 58359


def read(path: str) -> list[dict]:
    with open(path) as fh:
        return [json.loads(line) for line in fh]


records = read("data/dev_run/kggen.jsonl")
first: dict[str, dict] = {}
for row in sorted(read("data/prepared/text2kgbench/dev_inputs.jsonl"), key=lambda r: r["id"]):
    first.setdefault(row["ontology"], row)
expected = {row["id"]: row["text"] for row in first.values()}
ids = [r["id"] for r in records]
assert len(ids) == len(set(ids)) == 5 and set(ids) == set(expected), f"ID mismatch: {ids}"

rows, total = [], 0
for r in records:
    result = graphs(r)
    prompts = json.dumps([c["messages"] for c in r["calls"]])
    for n, call in enumerate(r["calls"], 1):
        tin, tout = call.get("input_tokens"), call.get("output_tokens")
        total += (tin or 0) + (tout or 0)
        rows.append(
            {
                "sentence_id": r["id"],
                "call": n,
                "calls_in_sentence": len(r["calls"]),
                "stage": stage(call),
                "finish_reason": call.get("finish_reason"),
                "input_tokens": tin,
                "output_tokens": tout,
                "error": call.get("error"),
                "sentence_status": result["status"],
                "sentence_outcome": result["outcome"],
                "sentence_error": (r.get("error") or "")[:200],
                "text_in_prompts": json.dumps(expected[r["id"]])[1:-1] in prompts,
                "relation_list_in_prompts": "Use only these predicates" in prompts,
            }
        )

out = Path("results/dev-v1")
out.mkdir(parents=True, exist_ok=True)
with (out / "kggen-audit.csv").open("w", newline="") as fh:
    writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
with (out / "kggen-graphs.jsonl").open("w") as fh:
    for r in records:
        fh.write(json.dumps(graphs(r), ensure_ascii=False) + "\n")

print("id\toutcome\tcalls\tin\tout\traw\tclustered")
for r in records:
    g = graphs(r)
    mine = [x for x in rows if x["sentence_id"] == r["id"]]
    tin = sum(x["input_tokens"] or 0 for x in mine)
    tout = sum(x["output_tokens"] or 0 for x in mine)
    kept = None if g["clustered"] is None else len(g["clustered"])
    print(r["id"], g["outcome"], len(mine), tin, tout, len(g["raw"]), kept, sep="\t")
print("total known:", total, "difference from 58359:", total - REPORTED_TOTAL)
missing = unknown_usage([c for r in records for c in r["calls"]])
print("calls with unknown input:", missing[0], "unknown output:", missing[1])
print("relation list found:", any(x["relation_list_in_prompts"] for x in rows))
print("text found in every sentence:", all(x["text_in_prompts"] for x in rows))
for x in rows:
    if x["finish_reason"] != "stop" or x["sentence_status"] != "ok":
        print(
            x["sentence_id"],
            x["call"],
            "of",
            x["calls_in_sentence"],
            x["finish_reason"],
            x["stage"],
        )
print("stages:", sorted({x["stage"] for x in rows}))
