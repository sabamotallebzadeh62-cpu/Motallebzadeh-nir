"""Five KGGen outcomes through ledger reload and report generation (#43).

Needs the benchmark and nltk: uv run --with nltk pytest tests/test_eval_report.py
"""

import json
import sys
from pathlib import Path

import pytest

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.eval_data import EvalData, load

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "dev"))

from eval_report import report  # noqa: E402
from kggen_adapter import graphs  # noqa: E402
from relation_map import MAP_SHA256  # noqa: E402

REPO = Path("data/raw/Text2KGBench")
OUTCOMES = {  # status, triples, finish reasons
    "ok": ("ok", [["A", "r", "B"]], ["stop"]),
    "valid_empty": ("ok", [], ["stop"]),
    "recovered": ("ok", [["A", "r", "B"]], ["length", "stop"]),
    "truncated": ("failed", [], ["length"]),
    "failed": ("failed", [], ["stop"]),
}


def test_report_keeps_all_five_outcomes_after_reload(tmp_path: Path) -> None:
    pytest.importorskip("nltk")
    if not REPO.exists():
        pytest.skip("Text2KGBench is not downloaded")
    full = load(Path("configs/data-manifest.json"), REPO)
    first = {full.texts[i]["ontology"]: i for i in sorted(full.texts, reverse=True)}
    ids = sorted(first.values())
    data = EvalData(
        {i: full.texts[i] for i in ids},
        full.predicates,
        {i: full.groups[i] for i in ids},
        [r for r in full.references if r["id"] in ids],
    )
    items = er.schedule("eval", ids, 1, 1)
    ledger = er.Ledger(tmp_path / "ledger.jsonl", "mark", items)
    sent = {"request": 1, "item": list(items[0]), "reserved": 1, "at": 0.0}
    ledger.sent[1] = ledger.write("sent", **sent)
    wanted = dict(zip(ids, OUTCOMES, strict=True))
    for item in items:
        if item.method == "D":
            status, triples, finish = OUTCOMES[wanted[item.sentence_id]]
            calls = [{"finish_reason": f} for f in finish]
            record = {"id": item.sentence_id, "status": status, "calls": calls}
            result = graphs(record | {"raw_triples": triples, "triples": triples})
        else:
            key = "verified_triples" if item.method == "C" else "triples"
            result = {"document_id": item.sentence_id, "status": "ok", key: []}
        parent = ledger.parent_of(item) if item.method == "C" else None
        ledger.finish(item, parent, result)

    reloaded = er.Ledger(tmp_path / "ledger.jsonl", "mark", items)
    protocol = {"split": "eval", "repeats": 1, "kggen_repeats": 1, "bootstrap_seed": 42}
    report(reloaded, data, protocol, REPO, tmp_path / "out", tmp_path / "work")

    lines = (tmp_path / "out" / "predictions.jsonl").read_text().splitlines()
    rows = [r for r in map(json.loads, lines) if r["method"] == "D" and r["names"] == "original"]
    assert {r["id"]: r["status"] for r in rows} == wanted
    assert {r["status"]: len(r["triples"]) for r in rows} == {
        "ok": 1,
        "valid_empty": 0,
        "recovered": 1,
        "truncated": 0,
        "failed": 0,
    }
    text = (tmp_path / "out" / "report.md").read_text()
    assert MAP_SHA256 in text
    for method in "ABCD":
        for names in ("original", "mapped"):
            assert f"| {method} | 1 | {names} |" in text
