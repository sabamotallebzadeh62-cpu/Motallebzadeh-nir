import json
from pathlib import Path
from typing import Any

import pytest

from motallebzadeh_nir.analysis import compare, decide, item_tokens, sentence_f1
from motallebzadeh_nir.eval_runner import Item

# Five ontologies of 20 sentences; the athlete one has a group of seven, the rest are single.
ONTOLOGY = {f"o{o}s{n:02d}": f"o{o}" for o in range(5) for n in range(20)}
GROUP = {i: "o0big" if i < "o0s07" else i for i in ONTOLOGY}


def table(gain: dict[str, float], cost_c: int = 200) -> tuple[Any, Any]:
    f1 = {(m, 1): {i: 0.4 + (gain.get(i, 0) if m == "C" else 0) for i in ONTOLOGY} for m in "BC"}
    tokens: Any = {(m, 1): dict.fromkeys(ONTOLOGY, 100 if m == "B" else cost_c) for m in "BC"}
    return f1, tokens


def run(gain: dict[str, float], **change: Any) -> dict[str, Any]:
    f1, tokens = table(gain, **change)
    return compare(f1, tokens, ONTOLOGY, GROUP, [1], draws=500)


def test_ontologies_and_sentences_are_weighted_as_agreed() -> None:
    out = run({i: 0.4 for i in ONTOLOGY if GROUP[i] == "o0big"})
    assert out["delta_c_minus_b"] == pytest.approx(2.8)
    assert out["decision"] == "inconclusive"
    assert out["rho"] == pytest.approx(0.5)
    assert out["b_meets_49"] is False


def test_constant_gain_and_no_gain() -> None:
    assert run(dict.fromkeys(ONTOLOGY, 0.05))["decision"] == "promising"
    none = run({})
    assert none["decision"] == "below target"
    assert none["b_meets_49"] is True
    assert run({}, cost_c=50)["b_meets_49"] is False


def test_decision_boundaries() -> None:
    assert decide(2.0, 0.1, 4) == "promising"
    assert decide(2.0, 0.0, 4) == "inconclusive"
    assert decide(1.0, -1, 1.9) == "below target"
    assert decide(1.0, -1, 2.0) == "inconclusive"


def test_unknown_cost_and_missing_rows() -> None:
    f1, tokens = table({})
    tokens["C", 1]["o0s00"] = None
    out = compare(f1, tokens, ONTOLOGY, GROUP, [1], draws=100)
    assert (out["rho"], out["b_meets_49"]) == (None, None)
    del f1["B", 1]["o0s00"]
    with pytest.raises(ValueError):
        compare(f1, tokens, ONTOLOGY, GROUP, [1], draws=100)


def test_c_is_charged_its_own_a_and_partial_usage_is_unknown() -> None:
    class Stub:
        sent: dict[int, dict[str, Any]] = {
            n: {"item": ["eval", m, 1, "s"]} for n, m in enumerate("ABC")
        }
        replies = {n: {"input_tokens": 10, "output_tokens": n} for n in range(3)}
        results = {Item("eval", "A", 1, "s"): {"result": {"triples": [1]}}}

        def requests_of(self, item: Item) -> list[int]:
            return [n for n, row in self.sent.items() if Item(*row["item"]) == item]

    ledger: Any = Stub()
    assert item_tokens(ledger, Item("eval", "C", 1, "s")) == 22
    assert item_tokens(ledger, Item("eval", "B", 1, "s")) == 11
    ledger.replies[0]["output_tokens"] = None
    assert item_tokens(ledger, Item("eval", "C", 1, "s")) is None


def test_sentence_f1_is_unrounded_and_checked(tmp_path: Path) -> None:
    row = {
        "id": "s",
        "f1": "0.67",
        "gt_triples": [["A b", "r", "c"], ["d", "r", "e"]],
        "filtered_llm_triples": [["a_b", "r", "C"]],
    }
    path = tmp_path / "cases_x.jsonl"
    path.write_text(json.dumps(row) + "\n")
    assert sentence_f1([path]) == {"s": pytest.approx(2 / 3)}
    path.write_text(json.dumps(row | {"f1": "0.50"}) + "\n")
    with pytest.raises(ValueError):
        sentence_f1([path])


def test_exact_margin_is_a_tie_not_below_target() -> None:
    f1 = {("B", r): dict.fromkeys(ONTOLOGY, 0.56) for r in (1, 2, 3)}
    f1 |= {("C", r): dict.fromkeys(ONTOLOGY, 0.58) for r in (1, 2, 3)}
    tokens: Any = {
        (m, r): dict.fromkeys(ONTOLOGY, 800 if m == "B" else 1000) for m in "BC" for r in (1, 2, 3)
    }
    out = compare(f1, tokens, ONTOLOGY, GROUP, [1, 2, 3], draws=200)
    assert (out["delta_c_minus_b"], out["decision"]) == (2.0, "promising")
    assert out["gain_of_margin_shown"] is True
    assert out["b_meets_49"] is False
    assert out["interval_b_minus_c"] == (-2.0, -2.0)


def test_equal_cost_and_invalid_cost() -> None:
    assert run({}, cost_c=100)["b_meets_49"] is False
    for bad in (0, -1, float("inf")):
        out = run({}, cost_c=bad)
        assert (out["rho"], out["b_meets_49"]) == (None, None)
