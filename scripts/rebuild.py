"""Rebuild the held-out tables and figures from saved outputs (#21). Makes no model call.

    git clone https://github.com/cenguix/Text2KGBench data/raw/Text2KGBench
    git -C data/raw/Text2KGBench checkout 50a3d255
    uv run --with matplotlib --with nltk python scripts/rebuild.py

Stops with an error if a rebuilt number differs from results/eval-live/full/report.md.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
import nltk

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from motallebzadeh_nir.analysis import compare, sentence_f1
from motallebzadeh_nir.eval_data import load

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "dev"))
from eval_report import mapped, strict  # noqa: E402
from eval_score import score  # noqa: E402

REPO = Path("data/raw/Text2KGBench")
RUN = Path("results/eval-live/full")
OUT = Path("results/eval/rebuild")
REPEATS = [1, 2, 3]


def save(name: str, rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    nltk.download("punkt_tab", quiet=True)  # tokenizer data used by the upstream scorer
    OUT.mkdir(parents=True, exist_ok=True)
    data = load(Path("configs/data-manifest.json"), REPO)
    ids = sorted(data.texts)
    ontology = {i: data.texts[i]["ontology"] for i in ids}
    cells: dict = defaultdict(list)
    for line in (RUN / "predictions.jsonl").read_text().splitlines():
        row = json.loads(line)
        cells[row.pop("names"), row.pop("method"), row.pop("repeat")].append(row)
    original = {(m, r): v for (n, m, r), v in cells.items() if n == "original"}
    saved = {(m, r): v for (n, m, r), v in cells.items() if n == "mapped"}
    rules = json.loads(Path("configs/relation-map-v1.json").read_text())["rules"]
    if mapped(original, data, REPO, rules) != saved:
        raise SystemExit("The mapped triples do not reproduce.")

    report = (RUN / "report.md").read_text()
    f1, table = {}, []
    for names, rows in (("original", original), ("mapped", saved)):
        work = Path("data/rebuild") / names
        averages = score(rows, data.references, REPO, work)
        for (method, repeat), cell in sorted(rows.items()):
            avg = averages[method, repeat]
            keys = ("avg_precision", "avg_recall", "avg_f1")
            official = "/".join(f"{float(avg[k]):.2f}" for k in keys)
            local = strict(cell, data)
            line = f"| {method} | {repeat} | {names} | {official} | "
            if line + "/".join(f"{x:.2f}" for x in local) + " |" not in report:
                raise SystemExit(f"Differs from report.md: {method} {repeat} {names}")
            f1[names, method, repeat] = sentence_f1(
                (work / f"{method}-{repeat}").glob("cases_*.jsonl")
            )
            table.append((method, names, repeat, f1[names, method, repeat], local[2]))

    def macro(values: dict, only: str | None = None) -> float:
        groups = defaultdict(list)
        for i, value in values.items():
            if only in (None, ontology[i]):
                groups[ontology[i]].append(value)
        return 100 * sum(sum(v) / len(v) for v in groups.values()) / len(groups)

    main_rows, onto_rows = [], []
    for method in "ABCD":
        out = {"method": method}
        for names in ("original", "mapped"):
            mine = [t for t in table if t[:2] == (method, names)]
            out[f"official_f1_{names}"] = f"{sum(macro(t[3]) for t in mine) / len(mine):.1f}"
            out[f"strict_f1_{names}"] = f"{100 * sum(t[4] for t in mine) / len(mine):.1f}"
        main_rows.append(out)
    for name in sorted(set(ontology.values())):
        out = {"ontology": name}
        for method in "ABC":
            values = [macro(f1["original", method, r], name) for r in REPEATS]
            out[method] = f"{sum(values) / len(values):.1f}"
        out["B_failed"] = sum(
            row["status"] == "failed" and ontology[row["id"]] == name
            for r in REPEATS
            for row in original["B", r]
        )
        onto_rows.append(out)

    usage = list(csv.DictReader((RUN / "usage.csv").open()))
    sent: dict = defaultdict(list)
    for u in usage:
        sent[u["method"], int(u["repeat"]), u["sentence_id"]].append(u)

    def tokens(method: str, repeat: int, i: str) -> int | None:
        rows = sent.get((method, repeat, i), [])
        if method == "C":
            rows = rows + sent.get(("A", repeat, i), [])
        values = [(u["input_tokens"], u["output_tokens"]) for u in rows]
        if not values or any("unknown" in v for v in values):
            return None
        return sum(int(a) + int(b) for a, b in values)

    cost = {(m, r): {i: tokens(m, r, i) for i in ids} for m in "BC" for r in REPEATS}
    group = data.groups
    cb = compare(
        {(m, r): f1["original", m, r] for m in "BC" for r in REPEATS},
        cost,
        ontology,
        group,
        REPEATS,
        seed=42,
    )
    expected = (
        f'"delta_c_minus_b": {cb["delta_c_minus_b"]}, "interval": {json.dumps(cb["interval"])}'
    )
    if expected not in report:
        raise SystemExit("C - B differs from report.md")
    ca = compare(  # post hoc: A takes the place of B
        {(m, r): f1["original", "A" if m == "B" else m, r] for m in "BC" for r in REPEATS},
        {key: dict.fromkeys(ids) for key in cost},
        ontology,
        group,
        REPEATS,
        seed=42,
    )

    failed = {
        (m, r, x["id"])
        for m in "BC"
        for r in REPEATS
        for x in original[m, r]
        if x["status"] == "failed"
    }
    kept: dict = {}
    for i in ids:
        ok = [r for r in REPEATS if ("B", r, i) not in failed and ("C", r, i) not in failed]
        if ok:
            kept[i] = ok
    pairs = sum(len(v) for v in kept.values())
    by_onto: dict = defaultdict(lambda: [0.0, 0])
    for i, ok in kept.items():
        total = by_onto[ontology[i]]
        total[0] += sum(f1["original", "C", r][i] - f1["original", "B", r][i] for r in ok)
        total[1] += len(ok)
    without = 100 * sum(t / n for t, n in by_onto.values()) / len(by_onto)

    checked = removed = 0
    for r in REPEATS:
        c_rows = {x["id"]: x for x in original["C", r]}
        for x in original["A", r]:
            c = c_rows[x["id"]]
            if c["status"] == "failed":
                continue
            before = {tuple(t) for t in x["triples"]}
            checked += len(before)
            removed += len(before - {tuple(t) for t in c["triples"]})

    token_rows = []
    for method in "ABCD":
        mine = [u for u in usage if u["method"] == method or (method == "C" and u["method"] == "A")]
        token_rows.append(
            {
                "method": method,
                "requests": len(mine),
                "known_input": sum(
                    int(u["input_tokens"]) for u in mine if u["input_tokens"] != "unknown"
                ),
                "known_output": sum(
                    int(u["output_tokens"]) for u in mine if u["output_tokens"] != "unknown"
                ),
                "unknown_requests": sum(
                    "unknown" in (u["input_tokens"], u["output_tokens"]) for u in mine
                ),
            }
        )
    save("main-table.csv", main_rows)
    save("by-ontology.csv", onto_rows)
    save("tokens.csv", token_rows)
    (OUT / "differences.json").write_text(
        json.dumps(
            {
                "C_minus_B": cb,
                "C_minus_A_post_hoc": ca,
                "C_minus_B_without_failed_pairs_post_hoc": {
                    "pairs": pairs,
                    "delta": round(without, 1),
                },
                "verifier": {"checked": checked, "removed": removed},
            },
            indent=2,
        )
        + "\n"
    )

    fig, ax = plt.subplots(figsize=(5, 3.4))
    for row, use in zip(main_rows[:3], token_rows[:3], strict=True):
        runs = 100 * len(REPEATS)
        x = (use["known_input"] + use["known_output"]) / runs
        y = float(row["official_f1_original"])
        ax.scatter(x, y, color="#a3245c", marker=">" if use["unknown_requests"] else "o")
        note = " (tokens: lower bound)" if use["unknown_requests"] else ""
        ax.annotate(
            f"{row['method']}{note}", (x, y), xytext=(6, 4), textcoords="offset points", fontsize=8
        )
    ax.set(
        xlabel="known tokens per sentence",
        ylabel="official F1 (%)",
        ylim=(35, 41),
        xlim=(500, 2600),
    )
    fig.tight_layout()
    fig.savefig(OUT / "quality-cost.pdf", metadata={"CreationDate": None})
    fig.savefig(OUT / "quality-cost.png", dpi=150)
    fig, ax = plt.subplots(figsize=(6, 3.2))
    labels = [r["ontology"].split("_", 2)[2] for r in onto_rows]
    for offset, (method, color) in enumerate(
        zip("ABC", ["#f2a7c3", "#d9548c", "#8a1c4a"], strict=True)
    ):
        ax.bar(
            [k + 0.27 * offset for k in range(5)],
            [float(r[method]) for r in onto_rows],
            0.26,
            label=method,
            color=color,
        )
    ax.set_xticks([k + 0.27 for k in range(5)], labels, fontsize=8)
    ax.set(ylabel="official F1 (%)", ylim=(0, 60))
    ax.legend(ncols=3)
    fig.tight_layout()
    fig.savefig(OUT / "by-ontology.pdf", metadata={"CreationDate": None})
    fig.savefig(OUT / "by-ontology.png", dpi=150)
    for row in main_rows:
        print(row)
    print(
        "C-B", cb["delta_c_minus_b"], cb["interval"], "C-A", ca["delta_c_minus_b"], ca["interval"]
    )
    print("without failed pairs", pairs, round(without, 1), "verifier", removed, "of", checked)
    print("All checks against report.md passed.")


if __name__ == "__main__":
    main()
