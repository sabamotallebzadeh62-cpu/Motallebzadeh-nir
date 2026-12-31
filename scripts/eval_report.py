"""Scores and usage of one run: official and strict, original and mapped names. No model call."""

import csv
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.analysis import compare, item_tokens, sentence_f1
from motallebzadeh_nir.eval_data import EvalData

sys.path.insert(0, str(Path(__file__).parent / "dev"))
from eval_score import score  # noqa: E402
from relation_map import MAP_SHA256, explain, load_rules, strict_key  # noqa: E402

Rows = dict[tuple[str, int], list[dict[str, Any]]]


def mapped(rows: Rows, data: EvalData, repo: Path, rules: list[dict[str, Any]]) -> Rows:
    """The same triples with relation names mapped to schema PIDs (never reads gold)."""
    ranges = {}
    for ontology in data.predicates:
        path = repo / f"data/dbpedia_webnlg/ontologies/{ontology[4:]}_ontology.json"
        relations = json.loads(path.read_text())["relations"]
        ranges[ontology] = {r["pid"]: r.get("range", "") for r in relations}

    def rename(triple: list[str], ontology: str) -> list[str]:
        named = dict(zip(("subject", "predicate", "object"), triple, strict=True))
        new = explain(named, ontology, data.predicates[ontology], rules, ranges[ontology])[0]
        return [new["subject"], new["predicate"], new["object"]]

    return {
        key: [
            r | {"triples": [rename(t, data.texts[r["id"]]["ontology"]) for t in r["triples"]]}
            for r in cell
        ]
        for key, cell in rows.items()
    }


def strict(cell: list[dict[str, Any]], data: EvalData) -> list[float]:
    """Sentence-macro P, R, F1 over all predicted triples, none filtered out."""
    gold = {r["id"]: r["triples"] for r in data.references}
    scores = []
    for row in cell:
        g = {strict_key(t["sub"], t["rel"], t["obj"]) for t in gold[row["id"]]}
        p = {strict_key(*t) for t in row["triples"]}
        hit = len(g & p)
        precision, recall = (hit / len(p), hit / len(g)) if p else (0.0, 0.0)
        f1 = 2 * precision * recall / (precision + recall) if hit else 0.0
        scores.append((precision, recall, f1))
    return [sum(s[k] for s in scores) / len(scores) for k in range(3)]


def usage_rows(ledger: er.Ledger) -> list[dict[str, Any]]:
    """One line per physical attempt, retries and failures included. Unknown is not zero."""
    out = []
    for number, sent in ledger.sent.items():
        reply = ledger.replies.get(number, {})
        item = er.Item(*sent["item"])
        row = item._asdict() | {"request": number}
        for key in ("input_tokens", "output_tokens"):
            value = reply.get(key)
            row[key] = "unknown" if value is None else value
        row["finish_reason"] = reply.get("finish_reason") or "no reply"
        out.append(row)
    return out


def revision() -> str:
    """Commit of the code that reads the map and writes the report."""
    command = ["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    return done.stdout.strip() or "unknown"


def report(
    ledger: er.Ledger,
    data: EvalData,
    protocol: dict[str, Any],
    repo: Path,
    out: Path,
    work: Path,
    rules_path: Path = Path("configs/relation-map-v1.json"),
) -> None:
    ids, repeats = sorted(data.texts), protocol["repeats"]
    original = er.predictions(ledger, protocol["split"], ids, repeats, protocol["kggen_repeats"])
    rules = load_rules(rules_path)
    variants = {"original": original, "mapped": mapped(original, data, repo, rules)}
    out.mkdir(parents=True, exist_ok=True)
    ontology = {r["id"]: r["ontology"] for r in data.references}
    numbers = list(range(1, repeats + 1))
    tokens = {
        (m, r): {i: item_tokens(ledger, er.Item(protocol["split"], m, r, i)) for i in ids}
        for m in "BC"
        for r in numbers
    }
    lines = [
        f"# Evaluation report, split `{protocol['split']}`",
        "",
        f"{len(ids)} sentences, {repeats} repeat(s) of A, B, C; D is KGGen.",
        "Failed and truncated sentences stay in the denominator.",
        "Official original names are the primary measure; mapped and strict are secondary.",
        "Some mapping aliases come from development outputs.",
        f"Map SHA-256 `{MAP_SHA256}`, consumer revision `{revision()}`.",
        "",
        "| Method | Repeat | Names | Official P/R/F1 | Strict P/R/F1 |",
        "|---|---|---|---|---|",
    ]
    predictions = []
    analyses = {}
    for name, rows in variants.items():
        averages = score(rows, data.references, repo, work / name)
        for (method, repeat), cell in sorted(rows.items()):
            avg = averages[method, repeat]
            official = "/".join(
                f"{float(avg[k]):.2f}" for k in ("avg_precision", "avg_recall", "avg_f1")
            )
            local = "/".join(f"{x:.2f}" for x in strict(cell, data))
            lines.append(f"| {method} | {repeat} | {name} | {official} | {local} |")
            predictions += [{"method": method, "repeat": repeat, "names": name} | r for r in cell]
        f1 = {
            (m, r): sentence_f1((work / name / f"{m}-{r}").glob("cases_*.jsonl"))
            for m in "BC"
            for r in numbers
        }
        analyses[name] = compare(
            f1, tokens, ontology, data.groups, numbers, seed=protocol["bootstrap_seed"]
        )
    lines += ["", "## C minus B (points) and token ratio rho = B / C", ""]
    lines += [f"- {name}: `{json.dumps(result)}`" for name, result in analyses.items()]
    usage = usage_rows(ledger)
    lines += ["", "## Usage (all attempts)", "", "| Method | Requests | Input | Output | Unknown |"]
    lines.append("|---|---|---|---|---|")
    for method in "ABCD":
        mine = [u for u in usage if u["method"] == method]
        known = [
            sum(u[k] for u in mine if u[k] != "unknown") for k in ("input_tokens", "output_tokens")
        ]
        unknown = sum("unknown" in (u["input_tokens"], u["output_tokens"]) for u in mine)
        lines.append(f"| {method} | {len(mine)} | {known[0]} | {known[1]} | {unknown} |")
    lines += ["", "Input and output are known subtotals; C excludes the A call it reuses."]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    (out / "predictions.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in predictions)
    )
    with (out / "usage.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(usage[0]))
        writer.writeheader()
        writer.writerows(usage)
