"""Offline tests of the live runner: fake client and generator, no network."""

import json
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.eval_data import load
from motallebzadeh_nir.window import MOSCOW, allowed
from test_eval_runner import Fake, reply

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_eval  # noqa: E402

PROTOCOL = yaml.safe_load((ROOT / "configs/eval-protocol.yaml").read_text())


def at(*parts: int) -> float:
    return datetime(*parts, tzinfo=MOSCOW).timestamp()  # type: ignore[misc,arg-type]


@pytest.mark.parametrize(
    ("moment", "margin", "ok"),
    [
        (at(2026, 12, 29, 12, 0), 0, False),  # Tuesday, working hours
        (at(2026, 12, 29, 20, 0), 15, True),
        (at(2026, 12, 30, 8, 50), 15, False),  # the row would run into working hours
        (at(2026, 12, 31, 12, 0), 15, True),
        (at(2027, 1, 5, 12, 0), 15, True),
        (at(2027, 1, 11, 12, 0), 0, False),
    ],
)
def test_window(moment: float, margin: int, ok: bool) -> None:
    assert allowed(moment, PROTOCOL["window"], margin) is ok


def pilot(tmp_path: Path, answer: Any, moment: float, note: str | None = None) -> list[str]:
    pytest.importorskip("nltk")
    if not run_eval.REPO.exists():
        pytest.skip("Text2KGBench is not checked out")
    protocol = PROTOCOL | {"split": "dev", "repeats": 1}
    data = load(Path(protocol["manifest"]), run_eval.REPO, "dev")

    def make_generate(client: er.CountingClient) -> Any:
        def generate(text: str) -> Any:
            used = {"model": protocol["model"], "temperature": 0.2, "seed": 17}
            usage = {"prompt_tokens": 5, "completion_tokens": 2}
            response = SimpleNamespace(usage=usage, choices=reply("x").choices)
            client.guarded(lambda: response, text, None, 4096, used)
            return [["A", "r", "B"]], [["A", "r", "B"]]

        return generate

    settings = Settings(llm_base_url="http://x", extractor_model=protocol["model"])
    problems: list[str] = run_eval.execute(
        "pilot",
        protocol,
        data,
        settings,
        Fake(answer),
        make_generate,
        tmp_path / "run",
        tmp_path / "out",
        note,
        clock=lambda: moment,
    )
    return problems


def empty(kwargs: dict[str, Any]) -> Any:
    return reply(json.dumps({"triples": []}))


def test_pilot_runs_scores_and_passes(tmp_path: Path) -> None:
    assert pilot(tmp_path, empty, at(2027, 1, 2, 12, 0)) == []
    text = (tmp_path / "out/report.md").read_text()
    assert "mapped" in text and "Strict" in text
    assert (tmp_path / "out/usage.csv").exists()


def test_working_hours_send_nothing(tmp_path: Path) -> None:
    with pytest.raises(er.LimitError, match="working hours"):
        pilot(tmp_path, empty, at(2026, 12, 29, 12, 0))
    assert not (tmp_path / "run/ledger.jsonl").exists()


def test_wrong_key_stops_and_resumes_after_reconcile(tmp_path: Path) -> None:
    class AuthenticationError(Exception):
        pass

    def refuse(kwargs: dict[str, Any]) -> Any:
        raise AuthenticationError("bad key")

    with pytest.raises(er.LimitError, match="API not working"):
        pilot(tmp_path, refuse, at(2027, 1, 2, 12, 0))
    assert '"result"' not in (tmp_path / "run/ledger.jsonl").read_text()
    with pytest.raises(er.LimitError, match="interrupted"):
        pilot(tmp_path, empty, at(2027, 1, 2, 12, 0))
    problems = pilot(tmp_path, empty, at(2027, 1, 2, 12, 0), note="key fixed")
    assert problems == ["some requests have unknown usage: check the gateway reply"]
