import sys
from pathlib import Path
from typing import Any

import pytest

from motallebzadeh_nir.extraction_types import Triple

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "dev"))

from kggen_adapter import graphs, stage  # noqa: E402
from kggen_outcome import (  # noqa: E402
    OUTCOMES,
    extraction_predictions,
    outcome_counts,
    predictions,
    unknown_usage,
)


def record(status: str, triples: list[list[str]], finish: list[str]) -> dict[str, Any]:
    return {
        "id": "x",
        "status": status,
        "raw_triples": [["A", "r", "B"]],
        "triples": triples,
        "calls": [{"finish_reason": f} for f in finish],
    }


@pytest.mark.parametrize(
    ("status", "triples", "finish", "outcome", "kept"),
    [
        ("ok", [["A", "r", "B"]], ["stop"], "ok", True),
        ("ok", [], ["stop"], "valid_empty", True),
        ("ok", [["A", "r", "B"]], ["length", "stop"], "recovered", True),
        ("ok", [], ["stop", "length"], "truncated", False),
        ("failed", [], ["stop", "length"], "truncated", False),
        ("failed", [], ["stop"], "failed", False),
    ],
)
def test_outcomes(
    status: str, triples: list[list[str]], finish: list[str], outcome: str, kept: bool
) -> None:
    result = graphs(record(status, triples, finish))
    assert result["outcome"] == outcome
    assert (result["clustered"] is not None) is kept
    assert result["status"] == ("ok" if kept else "failed")


def test_triples_follow_the_common_contract() -> None:
    made = graphs(record("ok", [["B", "is in", "C"], ["A", "is located in", "B"]], ["stop"]))
    triples = [Triple.model_validate(t) for t in made["clustered"]]
    assert [t.predicate for t in triples] == ["is located in", "is in"]
    assert len({t.triple_id for t in triples}) == 2


def test_missing_output_is_unknown_even_with_known_input() -> None:
    assert unknown_usage([{"input_tokens": 5, "output_tokens": None}]) == (0, 1)


def test_stage_comes_from_the_objective() -> None:
    call = {"messages": [{"content": "x, your objective is: \n   Find one cluster.\n  More"}]}
    assert stage(call) == "Find one cluster."


def test_adapter_output_reaches_the_report_for_all_outcomes() -> None:
    triple = [["A", "r", "B"]]
    made = [
        graphs(record("ok", triple, ["stop"])),
        graphs(record("ok", [], ["stop"])),
        graphs(record("ok", [["A", "r", "B"], ["C", "r", "D"]], ["length", "stop"])),
        graphs(record("failed", [], ["length"])),
        graphs(record("failed", [], ["stop"])),
    ]
    assert [len(predictions(row)) for row in made] == [1, 0, 2, 0, 0]
    assert outcome_counts([row["outcome"] for row in made]) == dict.fromkeys(OUTCOMES, 1)


@pytest.mark.parametrize(
    "change",
    [
        {"outcome": "empty"},
        {"status": "failed"},
        {"clustered": None},
        {"clustered": []},
        {"outcome": "truncated", "status": "failed"},
    ],
)
def test_inconsistent_graph_rows_are_rejected(change: dict[str, Any]) -> None:
    row = graphs(record("ok", [["A", "r", "B"]], ["stop"])) | change
    with pytest.raises(ValueError):
        predictions(row)


def test_failed_extraction_row_cannot_carry_predictions() -> None:
    assert extraction_predictions({"status": "failed", "triples": []}, "triples") == []
    with pytest.raises(ValueError):
        extraction_predictions({"status": "failed", "triples": [{}]}, "triples")
