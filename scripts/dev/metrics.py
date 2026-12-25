"""Scores from integer counts, rounded only in the final table."""

from typing import Any


def scores(matched: int, predicted: int, gold: int) -> tuple[float, float, float]:
    precision = matched / predicted if predicted else 0.0
    recall = matched / gold if gold else 0.0
    f1 = 2 * matched / (predicted + gold) if predicted + gold else 0.0
    return precision, recall, f1


def macro(rows: list[dict[str, Any]]) -> tuple[float, float, float]:
    """Average sentences within each ontology, then average the ontologies."""
    groups: dict[str, list[tuple[float, float, float]]] = {}
    for r in rows:
        value = scores(int(r["matched"]), int(r["predicted"]), int(r["gold"]))
        groups.setdefault(r["ontology"], []).append(value)
    means = [[sum(x[k] for x in v) / len(v) for k in range(3)] for v in groups.values()]
    p, r_, f = (sum(m[k] for m in means) / len(means) for k in range(3))
    return p, r_, f
