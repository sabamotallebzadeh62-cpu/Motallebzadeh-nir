"""Full offline rehearsal: the 100 frozen inputs, a fake model, the official scorer, the analysis.

Makes no model call. The fake answers are meaningless, so no score is printed or saved; only
coverage and request counts are. Run: uv run --with nltk python scripts/rehearsal.py
"""

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.analysis import compare, item_tokens, sentence_f1
from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.eval_data import load
from motallebzadeh_nir.extraction import ExtractionConfig

sys.path.insert(0, str(Path(__file__).parent / "dev"))
from eval_score import score  # noqa: E402
from kggen_adapter import graphs  # noqa: E402

REPO = Path("data/raw/Text2KGBench")
OUT = Path("results/eval-rehearsal/summary.txt")


def reply(content: str) -> Any:
    message = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=message, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    return SimpleNamespace(choices=[choice], usage=usage)


def main() -> None:
    protocol = yaml.safe_load(Path("configs/eval-protocol.yaml").read_text())
    # In memory only: the real file keeps both unknown, which blocks any live request.
    protocol |= {"past_bound": protocol["past_tokens"], "quota_remaining": "none"}
    data = load(Path(protocol["manifest"]), REPO)
    configs = {m: ExtractionConfig.from_yaml(Path(protocol[f"{m.lower()}_config"])) for m in "AB"}
    settings = Settings(
        llm_base_url="http://offline.invalid", extractor_model="iairlab/qwen3.8-27b"
    )
    ids = sorted(data.texts)
    repeats = protocol["repeats"]
    items = er.schedule(protocol["split"], ids, repeats, protocol["kggen_repeats"])

    def answer(**kwargs: Any) -> Any:
        user = kwargs["messages"][1]["content"]
        if user.startswith("Source text:"):
            lines = user.split("Triples:\n")[1].splitlines()
            keys = [line.split(":")[0] for line in lines]
            decisions = [{"id": k, "decision": "uncertain", "evidence": None} for k in keys]
            return reply(json.dumps({"decisions": decisions}))
        row = next(r for r in data.texts.values() if r["text"] in user)
        words = row["text"].split()
        triple = {
            "subject": words[0],
            "predicate": data.predicates[row["ontology"]][0],
            "object": words[-1],
            "evidence": row["text"],
        }
        return reply(json.dumps({"triples": [triple]}))

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=answer)))
    with tempfile.TemporaryDirectory() as tmp:
        mark = er.protocol_hash(protocol, data.texts, data.predicates, configs, settings)
        ledger = er.Ledger(Path(tmp) / "ledger.jsonl", mark, items)
        client = er.CountingClient(fake, ledger, protocol)

        def generate(text: str) -> tuple[list[list[str]], list[list[str]]]:
            usage = {"prompt_tokens": 10, "completion_tokens": 5}
            response = SimpleNamespace(usage=usage, choices=reply("fake").choices)
            used = {
                "model": protocol["model"],
                "temperature": protocol["temperature"],
                "seed": protocol["seeds"][0],
            }
            client.guarded(lambda: response, text, None, protocol["max_tokens"], used)
            return [["A", "r", "B"]], [["A", "r", "B"]]

        def everything() -> None:
            er.run(items, data.texts, data.predicates, client, configs, settings)
            er.run_kggen(items, data.texts, client, generate, graphs)

        everything()
        sent = ledger.totals()["requests"]
        everything()  # a second pass must send nothing
        if ledger.totals()["requests"] != sent:
            raise RuntimeError("resume sent requests again")
        rows = er.predictions(ledger, protocol["split"], ids, repeats, 1)
        averages = score(rows, data.references, REPO, Path(tmp) / "score")
        f1, tokens, ontology = {}, {}, {r["id"]: r["ontology"] for r in data.references}
        for method in "BC":
            for repeat in range(1, repeats + 1):
                folder = Path(tmp) / "score" / f"{method}-{repeat}"
                f1[method, repeat] = sentence_f1(folder.glob("cases_*.jsonl"))
                tokens[method, repeat] = {
                    i: item_tokens(ledger, er.Item(protocol["split"], method, repeat, i))
                    for i in ids
                }
        result = compare(
            f1,
            tokens,
            ontology,
            data.groups,
            list(range(1, repeats + 1)),
            seed=protocol["bootstrap_seed"],
        )
        count = Counter(item.method for item in ledger.results)
        lines = [
            "Offline rehearsal with a fake model. No model call, no scores reported.",
            f"sentences: {len(ids)}, source groups: {len(set(data.groups.values()))}",
            "results: " + ", ".join(f"{m} {count[m]}" for m in "ABCD"),
            f"fake requests: {sent}, new requests on the second pass: 0",
            f"official scorer cells (method x repeat): {len(averages)}",
            f"analysis completed: {result['rho'] is not None}",
        ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text(), end="")


if __name__ == "__main__":
    main()
