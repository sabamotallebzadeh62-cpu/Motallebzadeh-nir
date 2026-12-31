import csv
import json
import re
from collections import defaultdict

A = [
    "778adec5d46b4c5fb8afee0745a0d956",
    "6201b607101a465eba52e7719f93ac70",
    "7be12f7e29404af9934962fa12c3270e",
    "84a6c5c184a44b13b7b03ad5416490b8",
    "f585ce5b949c4942bb33a57cbec17b91",
]
B = [
    "68f8fd4e46e640bcbd7769f60b379044",
    "565abbb8265e4576a45563cd03690cf7",
    "bc4c7f0d1335460d8ffb7c543653f805",
    "f838fcc2ec734bada37e9888e9bf5b0c",
    "f31c3ab2a8824086bec52aead0fce34c",
]


def jl(path):
    with open(path) as fh:
        return [json.loads(line) for line in fh]


def logs(runs):
    return {r["document_id"]: r for x in runs for r in jl(f"data/logs/{x}/extraction_raw.jsonl")}


def key(s, r, o):
    return "".join(re.sub(r"(_|\s+)", "", x).lower() for x in (s, r, o))


def tokens(r):
    u = r["usage"]
    if not r["usage_complete"] or None in u.values():
        return None
    return u["input_tokens"], u["output_tokens"]


def by_id(rows):
    """Index by ID; a repeated ID would silently replace the earlier row."""
    out = {}
    for row in rows:
        if row["id"] in out:
            raise ValueError(f"duplicate ID: {row['id']}")
        out[row["id"]] = row
    return out


base = "data/prepared/text2kgbench/dev_"
inputs = by_id(jl(base + "inputs.jsonl"))
references = by_id(jl(base + "references.jsonl"))
if set(inputs) != set(references):
    raise ValueError("inputs and references have different IDs")
onto = {i: r["ontology"] for i, r in inputs.items()}
gold = {i: r["triples"] for i, r in references.items()}
a, b = logs(A), logs(B)
c = {r["document_id"]: r for r in jl("data/dev_run/C.jsonl")}
assert set(a) == set(b) == set(c) == set(gold), "missing sentences"


def main():
    table = []
    for name, res, field in [
        ("A", a, "triples"),
        ("B", b, "triples"),
        ("C", c, "verified_triples"),
    ]:
        scores, tin, tout, failed, unknown = defaultdict(list), 0, 0, 0, 0
        for i, ref in gold.items():
            row = res[i]
            rels = {t["rel"].replace(" ", "_") for t in ref}
            g = {key(t["sub"], t["rel"], t["obj"]) for t in ref}
            p = {
                key(t["subject"], t["predicate"], t["object"])
                for t in (row.get(field) or [])
                if t["predicate"] in rels
            }
            hit = len(g & p)
            pr, rc = (hit / len(p), hit / len(g)) if p else (0, 0)
            scores[onto[i]].append((pr, rc, 2 * pr * rc / (pr + rc) if pr + rc else 0))
            failed += row["status"] != "ok"
            for part in [a[i], row] if name == "C" else [row]:
                t = tokens(part)
                if t is None:
                    unknown += 1
                else:
                    tin, tout = tin + t[0], tout + t[1]
        per = [[sum(x[k] for x in v) / len(v) for k in range(3)] for v in scores.values()]
        precision, recall, f1 = [sum(x[k] for x in per) / len(per) for k in range(3)]
        n = len(gold)
        table.append(
            [
                name,
                f"{n - failed}/{n}",
                round(precision, 4),
                round(recall, 4),
                round(f1, 4),
                round(tin / n, 1),
                round(tout / n, 1),
                round((tin + tout) / n, 1),
                failed,
                unknown,
            ]
        )

    head = [
        "method",
        "ok/n",
        "P",
        "R",
        "F1",
        "in_tok",
        "out_tok",
        "total_tok",
        "failed",
        "unknown_usage",
    ]
    with open("data/dev_run/table.csv", "w", newline="") as fh:
        csv.writer(fh).writerows([head, *table])
    for row in [head, *table]:
        print(*row, sep="\t")


if __name__ == "__main__":
    main()
