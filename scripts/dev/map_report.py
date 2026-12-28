import hashlib
import json
import subprocess
import sys
from pathlib import Path

from kggen_outcome import extraction_predictions, outcome_counts, predictions
from relation_map import explain, index_exact, strict_key
from score import A, B, base, gold, jl, onto

MAP = Path("configs/relation-map-v1.json")
rules = json.loads(MAP.read_text())["rules"]
repo = Path("data/raw/Text2KGBench").resolve()
onto_dir = repo / "data/dbpedia_webnlg/ontologies"
work = Path("data/dev_run/mapping").resolve()

IDS = {
    "ont_11_meanoftransportation_train_162",
    "ont_3_airport_train_141",
    "ont_4_building_train_103",
    "ont_5_athlete_train_138",
    "ont_8_celestialbody_train_19",
}
graph_rows = jl("results/dev-v1/kggen-graphs.jsonl")
if len(graph_rows) != len(IDS):
    raise ValueError("expected exactly five KGGen graphs")
kggen = index_exact(graph_rows, "id", IDS)
ids = sorted(IDS, key=lambda i: onto[i])
text = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}


def logs(runs):
    rows = [r for x in runs for r in jl(f"data/logs/{x}/extraction_raw.jsonl")]
    return index_exact(rows, "document_id", IDS)


a, b = logs(A), logs(B)
c = index_exact(jl("data/dev_run/C.jsonl"), "document_id", IDS)
outcomes = {i: kggen[i]["outcome"] for i in ids}
sources = {"A": (a, "triples"), "B": (b, "triples"), "C": (c, "verified_triples")}
methods = {
    m: {i: extraction_predictions(rows[i], field) for i in ids}
    for m, (rows, field) in sources.items()
}
methods["D"] = {i: predictions(kggen[i]) for i in ids}
statuses = {m: {i: rows[i]["status"] for i in ids} for m, (rows, _) in sources.items()}
statuses["D"] = outcomes
pids, ranges = {}, {}
for i in ids:
    name = onto[i].removeprefix("ont_")
    schema = json.loads((onto_dir / f"{name}_ontology.json").read_text())
    pids[i] = [r["pid"] for r in schema["relations"]]
    ranges[i] = {r["pid"]: r.get("range", "") for r in schema["relations"]}


def official(label, preds):
    d = work / label
    d.mkdir(parents=True, exist_ok=True)
    names = [onto[i].removeprefix("ont_") for i in ids]
    for i, name in zip(ids, names, strict=True):
        gt = {"id": i, "sent": text[i], "triples": gold[i]}
        rows = [[t["subject"], t["predicate"], t["object"]] for t in preds[i]]
        (d / f"gt_{name}.jsonl").write_text(json.dumps(gt) + "\n")
        (d / f"sys_{name}.jsonl").write_text(json.dumps({"id": i, "triples": rows}) + "\n")
    (d / "avg.jsonl").unlink(missing_ok=True)
    cfg = {
        "onto_list": names,
        "avg_out_file": str(d / "avg.jsonl"),
        "path_patterns": {
            "sys": str(d / "sys_$$onto$$.jsonl"),
            "gt": str(d / "gt_$$onto$$.jsonl"),
            "onto": str(onto_dir / "$$onto$$_ontology.json"),
            "output": str(d / "cases_$$onto$$.jsonl"),
        },
    }
    (d / "config.json").write_text(json.dumps(cfg))
    script = str(repo / "src/evaluation/run_eval.py")
    args = [sys.executable, script, "--eval_config_path", str(d / "config.json")]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
    g = json.loads((d / "avg.jsonl").read_text().splitlines()[-1])
    return [float(g[k]) for k in ("avg_precision", "avg_recall", "avg_f1")]


def strict(preds):
    scores = []
    for i in ids:
        g = {strict_key(t["sub"], t["rel"], t["obj"]) for t in gold[i]}
        p = {strict_key(t["subject"], t["predicate"], t["object"]) for t in preds[i]}
        hit = len(g & p)
        pr, rc = (hit / len(p), hit / len(g)) if p else (0, 0)
        scores.append((pr, rc, 2 * pr * rc / (pr + rc) if pr + rc else 0))
    return [sum(s[k] for s in scores) / len(scores) for k in range(3)]


lines = [
    "| Method | Names | Official P/R/F1 | Unfiltered P/R/F1 | Schema coverage | Unmatched |",
    "|---|---|---|---|---|---|",
]
unmatched = set()
extract = []
for method, raw in methods.items():
    mapped = {}
    for i in ids:
        results = [explain(t, onto[i], pids[i], rules, ranges[i]) for t in raw[i]]
        mapped[i] = [new for new, _ in results]
        extract.append(
            {
                "method": method,
                "id": i,
                "outcome": statuses[method][i],
                "triples": [
                    {
                        "original": [old[k] for k in ("subject", "predicate", "object")],
                        "mapped": [new[k] for k in ("subject", "predicate", "object")],
                        "rule_status": status,
                    }
                    for old, (new, status) in zip(raw[i], results, strict=True)
                ],
            }
        )
    for variant, preds in (("original", raw), ("mapped", mapped)):
        total = sum(len(preds[i]) for i in ids)
        missing = [
            (onto[i], t["predicate"])
            for i in ids
            for t in preds[i]
            if t["predicate"] not in pids[i]
        ]
        if variant == "mapped":
            unmatched.update(missing)
        o = "/".join(f"{x:.2f}" for x in official(f"{method}-{variant}", preds))
        s = "/".join(f"{x:.2f}" for x in strict(preds))
        cover = f"{total - len(missing)}/{total}"
        lines.append(f"| {method} | {variant} | {o} | {s} | {cover} | {len(missing)} |")

Path("results/dev-v1/relation-map-extract.jsonl").write_text(
    "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in extract)
)
digest = hashlib.sha256(MAP.read_bytes()).hexdigest()
counts = outcome_counts(list(outcomes.values()))
report = [
    "# Relation map v1.2 (#43), exploratory",
    "",
    f"Map SHA-256: `{digest}`",
    f"{len(ids)} matched development sentences, one per ontology. No model calls.",
    "D outcomes: " + ", ".join(f"{k} {v}" for k, v in counts.items()) + ".",
    "All sentences stay in the denominator; truncated and failed ones count as no prediction.",
    "No unit or entity normalisation beyond case, spaces and underscores.",
    "PID coverage is not entity-type compatibility. Only the value format is checked.",
    "Some aliases come from the outputs of these same sentences: D is likely optimistic.",
    "Per-ID replay data: `relation-map-extract.jsonl`.",
    "",
    *lines,
    "",
    "Names left unmapped: " + ", ".join(f"{o}: {p}" for o, p in sorted(unmatched)),
]
Path("results/dev-v1/relation-map.md").write_text("\n".join(report) + "\n")
print("\n".join(report))
