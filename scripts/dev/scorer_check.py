"""Reject saved scorer cases that do not come from the current inputs (#41)."""

from typing import Any


def check_case(
    case: dict[str, Any],
    text: str,
    gold: list[dict[str, str]],
    predictions: list[dict[str, Any]],
) -> None:
    truth = [[t["sub"], t["rel"], t["obj"]] for t in gold]
    system = [[t["subject"], t["predicate"], t["object"]] for t in predictions]
    relations = {t[1].replace(" ", "_") for t in truth}
    expected = {
        "sent": text,
        "gt_triples": truth,
        "llm_triples": system,
        "filtered_llm_triples": [t for t in system if t[1] in relations],
    }
    for field, value in expected.items():
        if case.get(field) != value:
            raise ValueError(f"{case.get('id')}: stale scorer case ({field}); rerun official.py")
