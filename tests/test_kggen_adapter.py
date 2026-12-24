import runpy
from pathlib import Path

PATH = Path(__file__).parents[1] / "scripts" / "dev" / "kggen_adapter.py"
MODULE = runpy.run_path(str(PATH))
graphs, stage = MODULE["graphs"], MODULE["stage"]


def test_direction_and_raw_relation_are_preserved() -> None:
    record = {
        "id": "x",
        "status": "ok",
        "raw_triples": [["B", "is in", "C"], ["A", "is located in", "B"]],
        "triples": [["A", "is in", "B"]],
    }
    result = graphs(record)
    assert result["raw"][0] == {"subject": "A", "predicate": "is located in", "object": "B"}
    assert result["clustered"] == [{"subject": "A", "predicate": "is in", "object": "B"}]


def test_failed_sentence_keeps_raw_graph_only() -> None:
    record = {"id": "x", "status": "failed", "raw_triples": [["A", "r", "B"]], "triples": []}
    result = graphs(record)
    assert result["clustered"] is None
    assert len(result["raw"]) == 1


def test_stage_comes_from_the_objective() -> None:
    call = {"messages": [{"content": "x, your objective is: \n   Find one cluster.\n  More"}]}
    assert stage(call) == "Find one cluster."


def test_valid_empty_graph_is_not_a_failure() -> None:
    result = graphs({"id": "x", "status": "ok", "raw_triples": [], "triples": []})
    assert (result["outcome"], result["clustered"]) == ("empty", [])


def test_truncated_call_fails_even_without_an_exception() -> None:
    record = {
        "id": "x",
        "status": "ok",
        "raw_triples": [["A", "r", "B"]],
        "triples": [],
        "calls": [{"finish_reason": "length"}],
    }
    result = graphs(record)
    assert (result["status"], result["outcome"], result["clustered"]) == (
        "failed",
        "truncated",
        None,
    )


def test_error_without_truncation_is_failed() -> None:
    result = graphs({"id": "x", "status": "failed", "raw_triples": [], "triples": []})
    assert result["outcome"] == "failed"
