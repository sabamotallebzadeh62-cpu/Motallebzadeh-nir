"""KGGen coverage, graphs and cost for #48, from the local run log. No model call.

python3 results/eval/kggen_coverage.py
"""

import csv
import json
from pathlib import Path

OUT = Path("results/eval")
FULL = Path("results/eval-live/full")


def read_log() -> list[dict]:
    """The full-run log: the only one holding all 1000 results."""
    for path in sorted(Path("data/eval_runs").glob("full-*/ledger.jsonl")):
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        if sum(r["type"] == "result" for r in rows) == 1000:
            return rows
    raise SystemExit("No complete full-run log in data/eval_runs.")


def main() -> None:
    log = read_log()
    replies = {r["request"]: r for r in log if r["type"] == "reply"}
    results = {tuple(r["item"]): r for r in log if r["type"] == "result"}
    saved = [json.loads(x) for x in (FULL / "predictions.jsonl").read_text().splitlines()]
    pred = {(p["method"], p["names"], p["id"]): p for p in saved if p["repeat"] == 1}
    ids = sorted({p["id"] for p in saved})
    table, graphs = [], []
    for key in ids:
        row = results["eval", "D", 1, key]
        result = row["result"]
        clustered = [[t["subject"], t["predicate"], t["object"]] for t in result["clustered"] or []]
        if clustered != pred["D", "original", key]["triples"]:
            raise SystemExit(f"log and predictions.jsonl differ: {key}")
        sent = [replies.get(n, {}) for n in row["requests"]]
        cost = {}
        for name in ("input_tokens", "output_tokens"):
            cost[name] = sum(r.get(name) or 0 for r in sent)
        unknown = sum(None in (r.get("input_tokens"), r.get("output_tokens")) for r in sent)
        raw = [[t["subject"], t["predicate"], t["object"]] for t in result["raw"]]
        table.append(
            {
                "id": key,
                "d_outcome": result["outcome"],
                "a_repeat1_status": pred["A", "original", key]["status"],
                "b_repeat1_status": pred["B", "original", key]["status"],
                "c_repeat1_status": pred["C", "original", key]["status"],
                "requests": len(sent),
                **cost,
                "unknown_usage_requests": unknown,
                "raw_triples": len(raw),
                "clustered_triples": len(clustered),
            }
        )
        mapped = pred["D", "mapped", key]["triples"]
        graphs.append({"id": key, "raw": raw, "clustered": clustered, "mapped": mapped})
    with (OUT / "kggen-coverage.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    text = "".join(json.dumps(g, ensure_ascii=False) + "\n" for g in graphs)
    (OUT / "kggen-graphs.jsonl").write_text(text, encoding="utf-8")
    totals = {k: sum(r[k] for r in table) for k in ("requests", "input_tokens", "output_tokens")}
    print(f"{len(table)} sentences matched with repeat 1; {totals}")


if __name__ == "__main__":
    main()
