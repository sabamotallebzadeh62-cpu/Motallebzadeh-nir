import json
import re
from pathlib import Path

with open("data/prepared/text2kgbench/dev_inputs.jsonl") as fh:
    rows = [json.loads(line) for line in fh]
onts = {}
for f in Path("data/raw/Text2KGBench/data/dbpedia_webnlg/ontologies").glob("*_ontology.json"):
    d = json.loads(f.read_text())
    onts[d["id"]] = [r["pid"] for r in d["relations"]]

out = Path("data/dev_run")
out.mkdir(exist_ok=True)
for name in sorted({r["ontology"] for r in rows}):
    part = [r for r in rows if r["ontology"] == name]
    a = [{"document_id": r["id"], "chunk_id": r["id"], "text": r["text"]} for r in part]
    for method, base, data in [("A", "extraction-dev", a), ("B", "one-call-control-dev", part)]:
        inp = out / f"{method}_{name}.jsonl"
        inp.write_text("".join(json.dumps(x) + "\n" for x in data))
        cfg = Path(f"configs/{base}.yaml").read_text()
        cfg = re.sub(r"(?m)^input_path:.*$", f"input_path: {inp}", cfg)
        cfg = re.sub(r"(?m)^max_tokens:.*$", "max_tokens: 4096", cfg)
        cfg = re.sub(r"(?m)^name: (.*)$", rf"name: \1-{name}", cfg)
        cfg = cfg.rstrip() + f"\nallowed_predicates: {json.dumps(onts[name])}\n"
        (out / f"{method}_{name}.yaml").write_text(cfg)
    print(name, len(part), "sentences,", len(onts[name]), "relations")
