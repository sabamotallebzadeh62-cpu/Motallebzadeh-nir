import json
import subprocess
import sys
from pathlib import Path

from score import a, b, base, c, gold, jl, onto

repo = Path("data/raw/Text2KGBench").resolve()
out = Path("data/dev_run/official").resolve()
names = sorted({o.removeprefix("ont_") for o in onto.values()})

for m, res, field in [("A", a, "triples"), ("B", b, "triples"), ("C", c, "verified_triples")]:
    d = out / m
    d.mkdir(parents=True, exist_ok=True)
    for n in names:
        ids = [i for i in gold if onto[i] == "ont_" + n]
        text = {r["id"]: r["text"] for r in jl(base + "inputs.jsonl")}
        gt = [{"id": i, "sent": text[i], "triples": gold[i]} for i in ids]
        pred = [
            {
                "id": i,
                "triples": [
                    [t["subject"], t["predicate"], t["object"]] for t in (res[i].get(field) or [])
                ],
            }
            for i in ids
        ]
        for kind, rows in [("gt", gt), ("sys", pred)]:
            (d / f"{kind}_{n}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    for old in [d / "avg.jsonl", *d.glob("cases_*.jsonl")]:
        old.unlink(missing_ok=True)
    cfg = {
        "onto_list": names,
        "avg_out_file": str(d / "avg.jsonl"),
        "path_patterns": {
            "sys": str(d / "sys_$$onto$$.jsonl"),
            "gt": str(d / "gt_$$onto$$.jsonl"),
            "onto": str(repo / "data/dbpedia_webnlg/ontologies/$$onto$$_ontology.json"),
            "output": str(d / "cases_$$onto$$.jsonl"),
        },
    }
    (d / "config.json").write_text(json.dumps(cfg))
    subprocess.run(
        [
            sys.executable,
            str(repo / "src/evaluation/run_eval.py"),
            "--eval_config_path",
            str(d / "config.json"),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    g = json.loads((d / "avg.jsonl").read_text().splitlines()[-1])
    print(m, "P", g["avg_precision"], "R", g["avg_recall"], "F1", g["avg_f1"])
