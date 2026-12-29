"""Paired C - B analysis of the frozen protocol (#18, #49). Makes no model call.

Sentence F1 is recomputed unrounded from the triples the official scorer filtered.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from motallebzadeh_nir.eval_runner import Item, Ledger

MARGIN = 2.0  # percentage points
Key = tuple[str, int]  # (method, repeat)


def _normalized(triples: list[list[str]]) -> set[str]:
    """Same key as the upstream normalize_triple."""
    return {"".join(re.sub(r"(_|\s+)", "", part).lower() for part in t) for t in triples}


def sentence_f1(case_files: Iterable[Path]) -> dict[str, float]:
    """Read the scorer's cases_*.jsonl of one method and repeat."""
    out: dict[str, float] = {}
    for path in case_files:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            gold = _normalized(row["gt_triples"])
            pred = _normalized(row["filtered_llm_triples"])
            hit = len(gold & pred)
            value = 0.0
            if hit:  # the upstream formula, so rounding agrees with its "f1" string
                precision, recall = hit / len(pred), hit / len(gold)
                value = 2 * ((precision * recall) / (precision + recall))
            if f"{value:.2f}" != row["f1"] or row["id"] in out:
                raise ValueError(f"scorer case does not reproduce: {row['id']}")
            out[row["id"]] = value
    return out


def item_tokens(ledger: Ledger, item: Item) -> int | None:
    """Input plus output of every attempt; None if any count is missing. C includes its A."""
    wanted = [item, item._replace(method="A")] if item.method == "C" else [item]
    if item.method == "C":
        a = ledger.results.get(wanted[1])
        if a is None or (a["result"]["triples"] and not ledger.requests_of(item)):
            return None  # zero verifier calls are only real when A had no candidate
    elif not ledger.requests_of(item):
        return None
    if not ledger.requests_of(wanted[-1]):
        return None
    total = 0
    for number in [n for i in wanted for n in ledger.requests_of(i)]:
        reply = ledger.replies.get(number, {})
        tin, tout = reply.get("input_tokens"), reply.get("output_tokens")
        if tin is None or tout is None or tin < 0 or tout < 0 or tin == tout == 0:
            return None
        total += tin + tout
    return total


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def compare(
    f1: dict[Key, dict[str, float]],
    tokens: dict[Key, dict[str, int | None]],
    ontology: dict[str, str],
    group: dict[str, str],
    repeats: list[int],
    draws: int = 10_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Estimate and interval of C - B (points) and of rho = tokens B / tokens C.

    Whole source groups are resampled within each ontology; sentences are averaged inside an
    ontology, then ontologies and repeats count equally.
    """
    ids = sorted(ontology)
    keys = [(m, r) for m in "BC" for r in repeats]
    for key in keys:
        if set(f1.get(key, {})) != set(ids) or set(tokens.get(key, {})) != set(ids):
            raise ValueError(f"missing or extra IDs or repeat: {key}")

    def valid(key: Key, i: str) -> bool:
        value = tokens[key][i]
        if value is None or not 0 <= value < float("inf"):
            return False
        return value > 0 or key[0] != "C"

    known = all(valid(key, i) for key in keys for i in ids)

    def per_sentence(i: str) -> tuple[float, float, float]:
        delta = sum(f1["C", r][i] - f1["B", r][i] for r in repeats) / len(repeats)
        if not known:
            return 100 * delta, 0.0, 0.0
        b, c = (sum(tokens[m, r][i] or 0 for r in repeats) / len(repeats) for m in "BC")
        return 100 * delta, b, c

    values = {i: per_sentence(i) for i in ids}
    strata: dict[str, dict[str, list[str]]] = {}
    for i in ids:
        strata.setdefault(ontology[i], {}).setdefault(group[i], []).append(i)

    def statistic(chosen: list[list[list[str]]]) -> tuple[float, float]:
        means = []
        for groups in chosen:
            rows = [values[i] for g in groups for i in g]
            means.append([sum(column) / len(rows) for column in zip(*rows, strict=True)])
        delta, b, c = (sum(column) / len(means) for column in zip(*means, strict=True))
        return delta, b / c if c else float("nan")

    pools = [[strata[o][g] for g in sorted(strata[o])] for o in sorted(strata)]
    estimate, rho = statistic(pools)
    rng = random.Random(seed)
    samples = [statistic([rng.choices(p, k=len(p)) for p in pools]) for _ in range(draws)]
    low, high = (_exact(_percentile([s[0] for s in samples], q)) for q in (0.025, 0.975))
    estimate = _exact(estimate)
    result: dict[str, Any] = {
        "delta_c_minus_b": estimate,
        "interval": (low, high),
        "delta_b_minus_c": -estimate,
        "interval_b_minus_c": (-high, -low),
        "decision": decide(estimate, low, high),
        "gain_of_margin_shown": low >= MARGIN,
        "rho": None,
        "rho_interval": None,
        "b_meets_49": None,  # unknown cost: no cost verdict
    }
    if known:
        bounds = tuple(_exact(_percentile([s[1] for s in samples], q)) for q in (0.025, 0.975))
        result |= {
            "rho": rho,
            "rho_interval": bounds,
            "b_meets_49": high < MARGIN and bounds[1] < 1,
        }
    return result


def _exact(value: float) -> float:
    """Tie policy: values are compared after rounding to 9 decimals (removes float noise only)."""
    return round(value, 9)


def decide(estimate: float, low: float, high: float) -> str:
    if estimate >= MARGIN and low > 0:
        return "promising"
    return "below target" if high < MARGIN else "inconclusive"
