import hashlib
import json
import subprocess
import sys
from pathlib import Path

from relation_map import map_triple
from score import a, b, base, c, gold, jl, key, onto

MAP = Path("configs/relation-map-v1.json")
rules = json.loads(MAP.read_text())["rules"]
repo = Path("data/raw/Text2KGBench").resolve()
onto_dir = repo / "data/dbpedia_webnlg/ontologies"
work = Path("data/dev_run/mapping").resolve()

kggen = {r["id"]: r for r in jl("results/dev-v1/kggen-graphs.jsonl")}
ids = sorted(kggen, key=lambda i: onto[i])
assert len(ids) == len({onto[i] for i in ids}) == 5
text = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}
methods = {
    "A": {i: a[i]["triples"] for i in ids},
    "B": {i: b[i]["triples"] for i in ids},
    "C": {i: c[i]["verified_triples"] for i in ids},
    "D": {i: kggen[i]["clustered"] or [] for i in ids},
}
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
        g = {key(t["sub"], t["rel"], t["obj"]) for t in gold[i]}
        p = {key(t["subject"], t["predicate"], t["object"]) for t in preds[i]}
        hit = len(g & p)
        pr, rc = (hit / len(p), hit / len(g)) if p else (0, 0)
        scores.append((pr, rc, 2 * pr * rc / (pr + rc) if pr + rc else 0))
    return [sum(s[k] for s in scores) / len(scores) for k in range(3)]


lines = [
    "| Method | Names | Official P/R/F1 | Unfiltered P/R/F1 | Schema coverage | Unmatched |",
    "|---|---|---|---|---|---|",
]
unmatched = set()
for method, raw in methods.items():
    mapped = {i: [map_triple(t, onto[i], pids[i], rules, ranges[i]) for t in raw[i]] for i in ids}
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

digest = hashlib.sha256(MAP.read_bytes()).hexdigest()
report = [
    "# Relation map v1.1 (#43), exploratory",
    "",
    f"Map SHA-256: `{digest}`",
    "Five matched development sentences, one per ontology. No model calls.",
    "D is the clustered KGGen graph; its one failed sentence counts as an empty prediction.",
    "No unit or entity normalisation beyond case, spaces and underscores.",
    "Type check: a renamed triple needs a digit for number or date ranges, and a non-numeric",
    "object for entity ranges. Predictions carry no entity types, so classes are not verified.",
    "Five sentences only; some rules come from these KGGen outputs: D is likely optimistic.",
    "",
    *lines,
    "",
    "Names left unmapped: " + ", ".join(f"{o}: {p}" for o, p in sorted(unmatched)),
]
Path("results/dev-v1/relation-map.md").write_text("\n".join(report) + "\n")
print("\n".join(report))
