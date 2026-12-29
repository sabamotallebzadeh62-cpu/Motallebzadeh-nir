import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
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
            used = {
                "model": client.protocol["model"],
                "temperature": client.protocol["temperature"],
                "seed": 17,
            }
            client.guarded(send, text, None, 100, used)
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


def test_kggen_limits_survive_a_restart(tmp_path: Path) -> None:
    items = [er.Item("eval", "D", 1, "s1")]
    change = {"max_kggen_requests_per_item": 1}
    ledger, client = start(tmp_path / "l", Fake(), items, **change)
    client.item, client.calls = items[0], []
    client.item_started = client.clock()
    sent: list[str] = []
    generator(client, sent)("text")  # one request, then a simulated kill before the result
    ledger, client = start(tmp_path / "l", Fake(), items, **change)
    ledger.reconcile(items[0], "checked by the operator")
    er.run_kggen(items, {"s1": TEXTS["s1"]}, client, generator(client, sent), graphs)
    assert len(sent) == 1
    assert ledger.results[items[0]]["result"]["status"] == "failed"


def test_generator_clusters_and_falls_back_through_the_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Offline doubles stand in for dspy and kg_gen."""

    class LM:
        def __init__(self, model: str, **kwargs: Any) -> None:
            self.model, self.kwargs = model, kwargs

        def forward(self, prompt: Any = None, messages: Any = None, **kwargs: Any) -> Response:
            return Response()

    class KGGen:
        def __init__(self, model: str, **kwargs: Any) -> None:
            assert "seed" not in kwargs
            self.lm: Any = None

        def generate(self, input_data: str) -> Any:
            self.lm.forward(prompt="entities")
            self.lm.forward(prompt="entities again, as the adapter fallback does")
            return SimpleNamespace(relations=[("A", "r", "B"), ("a", "r", "B")])

        def cluster(self, graph: Any) -> Any:
            self.lm.forward(prompt="cluster")
            return SimpleNamespace(relations=[("A", "r", "B")])

    monkeypatch.setitem(sys.modules, "dspy", SimpleNamespace(LM=LM))
    monkeypatch.setitem(sys.modules, "kg_gen", SimpleNamespace(KGGen=KGGen))
    monkeypatch.delitem(sys.modules, "kggen_guard", raising=False)
    kggen_guard = importlib.import_module("kggen_guard")
    items = [er.Item("eval", "D", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(), items)
    generate = kggen_guard.generator(
        client,
        "openai/" + client.protocol["model"],
        seed=17,
        temperature=client.protocol["temperature"],
        max_tokens=client.protocol["max_tokens"],
    )
    er.run_kggen(items, {"s1": TEXTS["s1"]}, client, generate, graphs)
    assert ledger.totals()["requests"] == 3
    assert {row["settings"]["seed"] for row in ledger.sent.values()} == {17}
    assert len(ledger.results[items[0]]["result"]["clustered"]) == 1
    monkeypatch.delitem(sys.modules, "kggen_guard")
