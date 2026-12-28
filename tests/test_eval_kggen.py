import sys
from pathlib import Path
from typing import Any

import pytest

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.analysis import sentence_f1
from test_eval_runner import IDS, TEXTS, Fake, go, reply, start

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/dev"))
from eval_score import score  # noqa: E402
from kggen_adapter import graphs  # noqa: E402

REPO = Path(__file__).parents[1] / "data/raw/Text2KGBench"


class Response:
    def __init__(self, finish: str = "stop") -> None:
        self.usage = {"prompt_tokens": 5, "completion_tokens": 2}
        self.choices = reply("x", finish).choices


def generator(client: er.CountingClient, sent: list[str], calls: int = 1) -> Any:
    def generate(text: str) -> tuple[list[list[str]], list[list[str]]]:
        def send() -> Response:
            sent.append(text)
            return Response()

        for _ in range(calls):
            client.guarded(send, text, None, 100)
        return [["A", "r", "B"]], [["A", "r", "B"]]

    return generate


def test_kggen_runs_resumes_and_is_scored_with_the_grid(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 1, 1)
    ledger, client = start(tmp_path / "l", Fake(), items)
    go(client, items)
    sent: list[str] = []
    er.run_kggen(items, TEXTS, client, generator(client, sent), graphs)
    er.run_kggen(items, TEXTS, client, generator(client, sent), graphs)
    assert len(sent) == len(IDS)
    rows = er.predictions(ledger, "eval", IDS, 1, 1)[("D", 1)]
    assert [(r["status"], r["triples"]) for r in rows] == [("ok", [["A", "r", "B"]])] * len(IDS)


@pytest.mark.parametrize("change", [{"max_requests": 1}, {"past_bound": None}])
def test_kggen_stops_before_an_unsafe_request(tmp_path: Path, change: dict[str, Any]) -> None:
    items = [er.Item("eval", "D", 1, "s1")]
    _, client = start(tmp_path / "l", Fake(), items, **change)
    sent: list[str] = []

    def swallowing(text: str) -> tuple[list[list[str]], list[list[str]]]:
        try:  # like a library fallback that catches everything and tries again
            first = generator(client, sent, calls=2)
            return first(text)  # type: ignore[no-any-return]
        except Exception:
            return generator(client, sent)(text)  # type: ignore[no-any-return]

    with pytest.raises(er.LimitError):
        er.run_kggen(items, {"s1": TEXTS["s1"]}, client, swallowing, graphs)
    assert len(sent) == change.get("max_requests", 0)
    assert client.ledger.results == {}


def test_official_scorer_per_repeat(tmp_path: Path) -> None:
    pytest.importorskip("nltk")
    if not REPO.exists():
        pytest.skip("Text2KGBench is not checked out")
    triple = ["Bedford Aerodrome", "runwayLength", "1199"]
    refs = [
        {
            "id": "s1",
            "ontology": "ont_3_airport",
            "sent": "Bedford Aerodrome has a runway length of 1199.",
            "triples": [dict(zip(("sub", "rel", "obj"), triple, strict=True))],
        }
    ]
    rows = [{"id": "s1", "triples": [triple]}]
    out = score({("A", 1): rows, ("A", 2): [{"id": "s1", "triples": []}]}, refs, REPO, tmp_path)
    assert float(out["A", 1]["avg_f1"]) == 1.0
    assert float(out["A", 2]["avg_f1"]) == 0.0
    assert sentence_f1((tmp_path / "A-1").glob("cases_*.jsonl")) == {"s1": 1.0}
    with pytest.raises(ValueError):
        score({("A", 1): []}, refs, REPO, tmp_path)


@pytest.mark.parametrize(
    ("change", "allowed"),
    [({"max_kggen_requests_per_item": 2}, 2), ({"max_kggen_seconds_per_item": 0}, 0)],
)
def test_kggen_sentence_limit_fails_the_row(
    tmp_path: Path, change: dict[str, Any], allowed: int
) -> None:
    items = [er.Item("eval", "D", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(), items, **change)
    sent: list[str] = []
    er.run_kggen(items, {"s1": TEXTS["s1"]}, client, generator(client, sent, calls=5), graphs)
    assert len(sent) == allowed
    assert ledger.results[items[0]]["result"]["status"] == "failed"
