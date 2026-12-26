"""Reconcile A and C and write a comparison of the disputed cases (#41). Offline."""

import json
from pathlib import Path

from audit_c import check_record
from export_v1 import data, rows
from score import base, jl

texts = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}
a, c = data["A"], data["C"]
table, before, after = [], 0, 0
for i, c_row in c.items():
    check_record(a[i], a[i]["run_id"], c_row, texts[i])
    before += len(a[i]["triples"])
    after += len(c_row["verified_triples"])
    decisions = {d["triple_id"]: d for d in c_row["decisions"]}
    for t in a[i]["triples"]:
        d = decisions[t["triple_id"]]
        quote = t.get("evidence")
        if d["decision"] == "supported" and quote and quote in texts[i]:
            continue
        cells = [
            i,
            t["triple_id"],
            " / ".join(t[k] for k in ("subject", "predicate", "object")),
            json.dumps(quote, ensure_ascii=False),
            d["decision"],
            d.get("reason"),
            json.dumps(d.get("evidence"), ensure_ascii=False),
            d["call_id"],
        ]
        table.append("| " + " | ".join(str(x).replace("|", "/") for x in cells) + " |")
filtered = {m: sum(r["predicted"] for r in rows if r["method"] == m) for m in ("A", "C")}
lines = [
    "# A and C reconciliation (#41)",
    "",
    "Every C record matches its A run, with one decision per candidate and no changed triple.",
    f"Triples before the official filter: {before} -> {after}.",
    f"After the filter and deduplication: {filtered['A']} -> {filtered['C']}.",
    "",
    "Cases removed by C or failing an exact quote check on A:",
    "",
    "| Sentence | Triple ID | Triple | A quote | C decision | C reason | C quote | C call |",
    "|---|---|---|---|---|---|---|---|",
    *table,
]
Path("results/dev-v1/removals-audit.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines[2:6]))
print("disputed cases:", len(table))
