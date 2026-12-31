"""Contradictory saved results must not reach the scorer (#43)."""

import sys
from pathlib import Path
from typing import Any

import pytest

from motallebzadeh_nir import eval_runner as er

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "dev"))

from kggen_adapter import graphs  # noqa: E402
from kggen_outcome import extraction_predictions, predictions  # noqa: E402
from relation_map import load_rules  # noqa: E402

ITEM = er.Item("eval", "D", 1, "x")


def graph_row() -> dict[str, Any]:
    record = {
        "id": "x",
        "status": "ok",
        "raw_triples": [["A", "r", "B"]],
        "triples": [["A", "r", "B"]],
        "calls": [{"finish_reason": "stop"}],
    }
    return dict(graphs(record))


def reload(tmp_path: Path, result: dict[str, Any]) -> er.Ledger:
    er.Ledger(tmp_path / "l", "mark", [ITEM]).finish(ITEM, None, result)
    return er.Ledger(tmp_path / "l", "mark", [ITEM])


def export(ledger: er.Ledger) -> list[Any]:
    return er.predictions(ledger, "eval", ["x"], 0, 1)["D", 1]


def test_saved_graph_is_exported(tmp_path: Path) -> None:
    assert export(reload(tmp_path, graph_row()))[0]["triples"] == [["A", "r", "B"]]


@pytest.mark.parametrize(
    "change",
    [
        {"status": "failed", "outcome": "failed"},
        {"outcome": "valid_empty"},
        {"clustered": None},
        {"clustered": {}},
        {"clustered": [{"document_id": "y", "subject": "A", "predicate": "r", "object": "B"}]},
    ],
)
def test_contradictory_saved_graph_is_not_exported(tmp_path: Path, change: dict[str, Any]) -> None:
    ledger = reload(tmp_path, graph_row() | change)
    with pytest.raises(ValueError):
        export(ledger)


@pytest.mark.parametrize("graph", [None, {}, [{"document_id": "y"}]])
def test_successful_extraction_row_needs_its_own_list(graph: Any) -> None:
    with pytest.raises(ValueError):
        extraction_predictions({"status": "ok", "document_id": "x", "triples": graph}, "triples")
    with pytest.raises(ValueError):
        extraction_predictions({"status": "ok", "document_id": "x"}, "triples")


def test_triples_of_another_document_are_rejected() -> None:
    other = [{"document_id": "y", "subject": "A", "predicate": "r", "object": "B"}]
    with pytest.raises(ValueError):
        predictions(graph_row() | {"clustered": other})


def test_changed_relation_map_is_rejected(tmp_path: Path) -> None:
    assert load_rules(Path("configs/relation-map-v1.json"))
    changed = tmp_path / "map.json"
    changed.write_text('{"rules": []}')
    with pytest.raises(ValueError):
        load_rules(changed)
