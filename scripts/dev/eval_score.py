"""Official Text2KGBench scorer per (method, repeat). The upstream code is not changed."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def score(
    predictions: dict[tuple[str, int], list[dict[str, Any]]],
    references: list[dict[str, Any]],
    repo: Path,
    out: Path,
) -> dict[tuple[str, int], dict[str, Any]]:
    """references: {id, ontology (ont_<name>), sent, triples}. Returns the upstream averages."""
    gold = {r["id"]: r for r in references}
    if len(gold) != len(references):
        raise ValueError("duplicate reference IDs")
    names = sorted({r["ontology"].removeprefix("ont_") for r in references})
    results = {}
    for (method, repeat), rows in predictions.items():
        by_id = {r["id"]: r for r in rows}
        if len(by_id) != len(rows) or set(by_id) != set(gold):
            raise ValueError(f"missing, extra or duplicate IDs: {method} repeat {repeat}")
        d = (out / f"{method}-{repeat}").resolve()
        d.mkdir(parents=True, exist_ok=True)
        for name in names:
            ids = [i for i, r in gold.items() if r["ontology"] == "ont_" + name]
            files = {
                "gt": [{k: gold[i][k] for k in ("id", "sent", "triples")} for i in ids],
                "sys": [{"id": i, "triples": by_id[i]["triples"]} for i in ids],
            }
            for kind, lines in files.items():
                text = "".join(json.dumps(x) + "\n" for x in lines)
                (d / f"{kind}_{name}.jsonl").write_text(text)
        (d / "avg.jsonl").unlink(missing_ok=True)
        ontology = repo.resolve() / "data/dbpedia_webnlg/ontologies/$$onto$$_ontology.json"
        config = {
            "onto_list": names,
            "avg_out_file": str(d / "avg.jsonl"),
            "path_patterns": {
                "sys": str(d / "sys_$$onto$$.jsonl"),
                "gt": str(d / "gt_$$onto$$.jsonl"),
                "onto": str(ontology),
                "output": str(d / "cases_$$onto$$.jsonl"),
            },
        }
        (d / "config.json").write_text(json.dumps(config))
        script = repo.resolve() / "src/evaluation/run_eval.py"
        command = [sys.executable, str(script), "--eval_config_path", str(d / "config.json")]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        results[method, repeat] = json.loads((d / "avg.jsonl").read_text().splitlines()[-1])
    return results
