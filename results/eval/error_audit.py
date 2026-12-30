"""Sample and tabulate the error audit of #50 from saved outputs. No model call.

python results/eval/error_audit.py          # write error-audit.csv
python results/eval/error_audit.py --show   # print the sources only, no gold
"""

import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, "src")
from motallebzadeh_nir.eval_data import load  # noqa: E402

SEED, LIMIT = 2027, 20

# AI-suggested judgments (Claude), made with gold visible: the author must confirm each one.
NOTES = {
    "ont_11_meanoftransportation_test_64": (
        "'manufactures the Audi A1', 'founded by', 'subsidiary of'",
        "annotation mismatch; B truncated",
        "A/C 'Audi product Audi A1' is true; gold states the inverse (manufacturer).",
    ),
    "ont_3_airport_test_34": (
        "first sentence (location); '210 metres', '2744.0 metres'",
        "annotation mismatch and format; B truncated",
        "Location split into three parts; unit kept in runway length; "
        "elevation relation variant differs from gold.",
    ),
    "ont_4_building_test_61": (
        "'architect of the grounds', 'buildings in Chinatown'",
        "truncation: valid facts lost in B and C",
        "C verification hit the output limit and lost all A triples, including a true birthPlace. "
        "A's triple with 'significant buildings' as subject is badly formed.",
    ),
    "ont_5_athlete_test_23": (
        "'has also played with the Los Angeles Rams'",
        "lost valid fact (ambiguous wording)",
        "C removed formerTeam, which gold has; the text does not say 'former' explicitly.",
    ),
    "ont_11_meanoftransportation_test_32": (
        "'built by Finland', 'the builder is in Helsinki'",
        "factual/format error (A, C); B truncated",
        "'builder location Helsinki' uses a placeholder as subject; verifier kept it.",
    ),
    "ont_3_airport_test_66": (
        "'part of Harrietstown New York', 'has an airport'",
        "ambiguity and annotation mismatch; B truncated",
        "'location Saranac Lake' is an inference from 'has an airport'; gold uses cityServed "
        "and splits Harrietstown from New York.",
    ),
    "ont_11_meanoftransportation_test_30": (
        "'built in Helsinki, Finland', 'Sauli Niinisto is a leader'",
        "annotation mismatch and normalization; B truncated",
        "assembly instead of builder; gold spells Niinistö, the text does not.",
    ),
    "ont_3_airport_test_17": (
        "'has the location identifier VIAG'",
        "lost valid fact (ambiguous wording)",
        "C removed icaoLocationIdentifier VIAG, which gold has; the text does not say ICAO. "
        "Gold quotes the value, so the official scorer would not have matched it anyway.",
    ),
}


# Accepted by the author from AI suggestions; not an independent judgment.
ACCEPTED = {
    "ont_11_meanoftransportation_test_64": "C correct; gold differs in direction and relation.",
    "ont_3_airport_test_34": "Facts correct; location split into three parts (format).",
    "ont_4_building_test_61": "C empty after truncation; true facts lost.",
    "ont_5_athlete_test_23": "Debatable removal: text only says he also played with the Rams.",
    "ont_11_meanoftransportation_test_32": "'builder location Helsinki' is malformed; kept by C.",
    "ont_3_airport_test_66": "Acceptable; airport location is inferred from 'has an airport'.",
    "ont_11_meanoftransportation_test_30": "Matches text; gold differs in relation and spelling.",
    "ont_3_airport_test_17": "Removal of VIAG likely wrong: the text states the identifier.",
}


def main() -> None:
    data = load(Path("configs/data-manifest.json"), Path("data/raw/Text2KGBench"))
    lines = Path("results/eval-live/full/predictions.jsonl").read_text().splitlines()
    rows = [json.loads(x) for x in lines]
    cell = {
        (r["method"], r["id"]): r for r in rows if r["repeat"] == 1 and r["names"] == "original"
    }

    def triples(method: str, key: str) -> set[tuple[str, ...]]:
        return {tuple(t) for t in cell[method, key]["triples"]}

    eligible = [
        k
        for k in sorted(data.texts)
        if triples("A", k) != triples("C", k)
        or any(cell[m, k]["status"] == "failed" for m in "ABCD")
    ]
    groups: dict[str, list[str]] = {}
    for key in eligible:
        groups.setdefault(data.texts[key]["ontology"], []).append(key)
    rng = random.Random(SEED)
    for name in sorted(groups):
        rng.shuffle(groups[name])
    chosen: list[str] = []
    while any(groups.values()) and len(chosen) < LIMIT:
        for name in sorted(groups):
            if groups[name] and len(chosen) < LIMIT:
                chosen.append(groups[name].pop(0))

    if "--show" in sys.argv:
        for key in chosen:
            print(f"\n{key}\n{data.texts[key]['text']}")
            for method in "ABCD":
                row = cell[method, key]
                print(f"  {method} ({row['status']}): {row['triples']}")
        return

    gold = {r["id"]: {t["rel"] for t in r["triples"]} for r in data.references}
    table = []
    for key in chosen:
        removed = sorted(triples("A", key) - triples("C", key))
        if cell["C", key]["status"] == "failed":
            decision = "verification call failed"
        elif removed:
            decision = "removed: " + "; ".join(" | ".join(t) for t in removed)
        else:
            decision = "kept all"
        evidence, category, reason = NOTES[key]
        # The official scorer drops predicates that the sentence's gold does not use.
        dropped = {
            m: sorted({t[1] for t in triples(m, key) if t[1].replace(" ", "_") not in gold[key]})
            for m in "ABCD"
        }
        table.append(
            {
                "id": key,
                "evidence": evidence,
                "statuses": " ".join(f"{m}={cell[m, key]['status']}" for m in "ABCD"),
                "verifier_decision": decision,
                "own_judgment": f"AI-suggested, accepted by author: {ACCEPTED[key]}",
                "suggested_category": category,
                "suggested_reason": reason,
                "discarded_by_official_filter": "; ".join(
                    f"{m}: {', '.join(v)}" for m, v in dropped.items() if v
                ),
            }
        )
    with Path("results/eval/error-audit.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    print(f"eligible {len(eligible)}, inspected {len(chosen)}")


if __name__ == "__main__":
    main()
