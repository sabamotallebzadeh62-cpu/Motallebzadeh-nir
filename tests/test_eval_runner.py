"""Offline tests of the evaluation runner (#46). Fake client only."""

import json
import socket
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import openai
import pytest

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.extraction import ExtractionConfig

ROOT = Path(__file__).parents[1]
TEXT = "Paris is in France."
IDS = ["s1", "s2"]
TEXTS = {i: {"id": i, "text": TEXT, "ontology": "o"} for i in IDS}
GOOD = {"subject": "Paris", "predicate": "country", "object": "France", "evidence": TEXT}
CONFIGS = {
    "A": ExtractionConfig.from_yaml(ROOT / "configs" / "extraction-dev.yaml"),
    "B": ExtractionConfig.from_yaml(ROOT / "configs" / "one-call-control-dev.yaml"),
}
PROTOCOL: dict[str, Any] = {
    "max_tokens": 100,
    "temperature": 0.2,
    "model": Settings(llm_base_url="http://x").extractor_model,
    "seeds": [17, 29, 43],
    "max_format_repairs": 1,
    "transport_retries": 2,
    "max_requests": 100,
    "max_kggen_requests_per_item": 40,
    "max_kggen_seconds_per_item": 600,
    "max_total_tokens": 100_000,
    "past_tokens": 0,
    "past_bound": 0,
    "quota_remaining": 100_000,
    "max_stage_tokens": {"A": 100_000, "B": 100_000, "C": 100_000, "D": 100_000},
    "max_seconds": 60,
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def reply(content: str, finish: str = "stop", usage: bool = True) -> Any:
    choice = SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish)
    tokens = SimpleNamespace(prompt_tokens=5, completion_tokens=2) if usage else None
    return SimpleNamespace(choices=[choice], usage=tokens)


def normal(kwargs: dict[str, Any]) -> Any:
    user = kwargs["messages"][1]["content"]
    if user.startswith("Source text:"):
        ids = [line.split(":")[0] for line in user.split("Triples:\n")[1].splitlines()]
        decisions = [{"id": i, "decision": "supported", "evidence": TEXT} for i in ids]
        return reply(json.dumps({"decisions": decisions}))
    return reply(json.dumps({"triples": [GOOD]}))


class Fake:
    def __init__(self, answer: Callable[[dict[str, Any]], Any] = normal) -> None:
        self.answer = answer
        self.seen: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs: Any) -> Any:
        self.seen.append(kwargs)
        return self.answer(kwargs)


SETTINGS = Settings(llm_base_url="http://x")
PREDICATES = {"o": ["country"]}


def start(
    path: Path, fake: Fake, items: list[er.Item], **limits: Any
) -> tuple[er.Ledger, er.CountingClient]:
    protocol = PROTOCOL | limits
    texts = {i.sentence_id: TEXTS[i.sentence_id] for i in items}
    mark = er.protocol_hash(PROTOCOL, texts, PREDICATES, CONFIGS, SETTINGS)
    ledger = er.Ledger(path, mark, items)
    client = er.CountingClient(fake, ledger, protocol)
    return ledger, client


def go(client: er.CountingClient, items: list[er.Item]) -> None:
    texts = {i.sentence_id: TEXTS[i.sentence_id] for i in items}
    er.run(items, texts, PREDICATES, client, CONFIGS, SETTINGS)


def test_schedule_has_900_abc_and_100_d_rows() -> None:
    items = er.schedule("eval", [str(n) for n in range(100)], 3, 1)
    assert len(set(items)) == 1000
    assert sum(i.method == "D" for i in items) == 100


def test_repeats_are_separate_and_settings_are_explicit(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 3, 0)
    fake = Fake()
    ledger, client = start(tmp_path / "l", fake, items)
    go(client, items)
    assert len(ledger.results) == 18
    assert len(fake.seen) == 18
    assert {(c["temperature"], c["max_tokens"]) for c in fake.seen} == {(0.2, 100)}
    assert len(er.predictions(ledger, "eval", IDS, 3)) == 9
    assert [c["seed"] for c in fake.seen] == [s for s in (17, 29, 43) for _ in range(6)]


def stop_before_request(ledger: er.Ledger, number: int) -> None:
    """Simulated kill before the given request is written, so nothing of it was sent."""
    write = ledger.write

    def killed(kind: str, **fields: Any) -> dict[str, Any]:
        if kind == "sent" and fields["request"] == number:
            raise KeyboardInterrupt
        return write(kind, **fields)

    ledger.write = killed  # type: ignore[method-assign]


def test_interrupted_run_resumes_only_missing_work(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 2, 0)
    ledger, client = start(tmp_path / "l", Fake(), items)
    stop_before_request(ledger, 5)
    with pytest.raises(KeyboardInterrupt):
        go(client, items)
    with pytest.raises(ValueError, match="incomplete"):
        er.predictions(ledger, "eval", IDS, 2)
    fake = Fake()
    ledger, client = start(tmp_path / "l", fake, items)
    go(client, items)
    assert len(fake.seen) == 8
    assert ledger.totals()["requests"] == 12


def test_crash_during_a_request_leaves_unknown_usage(tmp_path: Path) -> None:
    def crash(kwargs: dict[str, Any]) -> Any:
        raise KeyboardInterrupt

    items = er.schedule("eval", ["s1"], 1, 0)
    _, client = start(tmp_path / "l", Fake(crash), items)
    with pytest.raises(KeyboardInterrupt):
        go(client, items)
    fake = Fake()
    ledger, client = start(tmp_path / "l", fake, items)
    with pytest.raises(er.LimitError, match="interrupted"):
        go(client, items)
    assert fake.seen == []
    ledger.reconcile(items[0], "checked by the operator")
    go(client, items)
    assert ledger.totals()["requests"] == 4
    assert ledger.totals()["unknown_usage"] == 1


@pytest.mark.parametrize("limit", [{"max_total_tokens": 7}, {"max_seconds": 0}])
def test_token_and_time_limits_stop_requests(tmp_path: Path, limit: dict[str, int]) -> None:
    items = er.schedule("eval", IDS, 1, 0)
    fake = Fake()
    _, client = start(tmp_path / "l", fake, items, **limit)
    with pytest.raises(er.LimitError):
        go(client, items)
    assert len(fake.seen) <= 1


def test_transport_and_format_retries_are_all_counted(tmp_path: Path) -> None:
    def timeout() -> Any:
        raise openai.APITimeoutError(request=cast(Any, None))

    answers: list[Callable[[], Any]] = [
        timeout,
        lambda: reply("bad"),
        lambda: reply('{"triples": []}'),
    ]
    items = [er.Item("eval", "A", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(lambda k: answers.pop(0)()), items)
    go(client, items)
    assert ledger.totals()["requests"] == 3
    assert ledger.totals()["unknown_usage"] == 1


def test_zero_candidates_need_no_verifier_call(tmp_path: Path) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    fake = Fake(lambda k: reply('{"triples": []}'))
    ledger, client = start(tmp_path / "l", fake, items)
    go(client, items)
    assert len(fake.seen) == 2
    assert ledger.results[items[2]]["result"]["status"] == "ok"


@pytest.mark.parametrize("usage", [True, False])
def test_truncation_and_missing_usage(tmp_path: Path, usage: bool) -> None:
    items = [er.Item("eval", "A", 1, "s1")]
    fake = Fake(lambda k: reply("{", "length", usage))
    ledger, client = start(tmp_path / "l", fake, items)
    go(client, items)
    assert ledger.results[items[0]]["result"]["status"] == "failed"
    assert ledger.totals()["unknown_usage"] == int(not usage)


def test_wrong_protocol_duplicate_and_wrong_parent_are_rejected(tmp_path: Path) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    path = tmp_path / "l"
    _, client = start(path, Fake(), items)
    go(client, items)
    saved = path.read_text()
    mark = client.ledger.hash
    with pytest.raises(ValueError, match="protocol"):
        er.Ledger(path, "other", items)
    path.write_text(saved + saved.splitlines()[-1] + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        er.Ledger(path, mark, items)
    rows = [json.loads(line) for line in saved.splitlines()]
    rows[-1]["parent"] = "other"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match="parent"):
        er.Ledger(path, mark, items)


def test_gold_fields_and_bad_coverage_are_rejected() -> None:
    row = TEXTS["s1"]
    er.check_inputs([row], {"s1"})
    for rows in ([row | {"triples": "gold"}], [row, row], []):
        with pytest.raises(ValueError):
            er.check_inputs(rows, {"s1"})


def test_fingerprint_changes_with_settings_and_inputs() -> None:
    base = er.fingerprint(PROTOCOL, [TEXTS["s1"]], ["prompt"])
    assert er.fingerprint(PROTOCOL | {"temperature": 1.0}, [TEXTS["s1"]], ["prompt"]) != base
    assert er.fingerprint(PROTOCOL, [TEXTS["s2"]], ["prompt"]) != base
    assert er.fingerprint(PROTOCOL, [TEXTS["s1"]], ["other"]) != base


def test_next_call_is_refused_before_it_can_pass_the_cap(tmp_path: Path) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    for limits in (
        {"past_bound": 99_999},
        {"past_bound": None},
        {"quota_remaining": None},
        {"quota_remaining": 150},
        {"max_total_tokens": 150},
        {"max_stage_tokens": {"A": 150, "B": 100_000, "C": 100_000}},
    ):
        fake = Fake()
        _, client = start(tmp_path / str(len(list(tmp_path.iterdir()))), fake, items, **limits)
        with pytest.raises(er.LimitError):
            go(client, items)
        assert fake.seen == []


def test_unknown_usage_keeps_its_reservation_and_known_tokens(tmp_path: Path) -> None:
    answers = [reply("bad", usage=False), reply('{"triples": []}')]
    items = [er.Item("eval", "A", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(lambda k: answers.pop(0)), items)
    go(client, items)
    assert ledger.charged() == ledger.sent[1]["reserved"] + 7


def test_usage_above_reservation_or_no_output_limit_stops(tmp_path: Path) -> None:
    with pytest.raises(er.LimitError):
        er.worst_case({"messages": []})
    big = reply('{"triples": []}')
    big.usage.completion_tokens = 10**6
    items = [er.Item("eval", "A", 1, "s1")]
    _, client = start(tmp_path / "l", Fake(lambda k: big), items)
    with pytest.raises(er.LimitError):
        go(client, items)


def test_resume_does_not_charge_finished_rows_again(tmp_path: Path) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    ledger, client = start(tmp_path / "l", Fake(), items)
    go(client, items)
    spent = ledger.charged()
    assert spent == 3 * 7  # A is used by C but paid once
    fake = Fake()
    ledger, client = start(tmp_path / "l", fake, items)
    go(client, items)
    assert (fake.seen, ledger.charged()) == ([], spent)


def test_stop_between_verifier_batches_is_not_sent_again(tmp_path: Path) -> None:
    many = [GOOD | {"object": f"France {n}"} for n in range(11)]

    def answer(kwargs: dict[str, Any]) -> Any:
        if kwargs["messages"][1]["content"].startswith("Source text:"):
            return normal(kwargs)
        return reply(json.dumps({"triples": many}))

    items = er.schedule("eval", ["s1"], 1, 0)
    big = {"max_total_tokens": 10**6, "max_stage_tokens": {m: 10**6 for m in "ABC"}}
    fake = Fake(answer)
    ledger, client = start(tmp_path / "l", fake, items, **big)
    stop_before_request(ledger, 4)
    with pytest.raises(KeyboardInterrupt):
        go(client, items)
    fake = Fake(answer)
    _, client = start(tmp_path / "l", fake, items, **big)
    with pytest.raises(er.LimitError, match="interrupted"):
        go(client, items)
    assert fake.seen == []


def test_crash_after_the_reply_is_not_sent_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    ledger, client = start(tmp_path / "l", Fake(), items)
    write = ledger.write

    def crash(kind: str, **fields: Any) -> dict[str, Any]:
        if kind == "result":
            raise KeyboardInterrupt
        return write(kind, **fields)

    monkeypatch.setattr(ledger, "write", crash)
    with pytest.raises(KeyboardInterrupt):
        go(client, items)
    fake = Fake()
    _, client = start(tmp_path / "l", fake, items)
    with pytest.raises(er.LimitError, match="interrupted"):
        go(client, items)
    assert fake.seen == []


def test_restart_does_not_reset_the_clock(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 1, 0)
    ledger, client = start(tmp_path / "l", Fake(), items)
    stop_before_request(ledger, 2)
    client.clock = lambda: 1000.0
    with pytest.raises(KeyboardInterrupt):
        go(client, items)
    fake = Fake()
    _, client = start(tmp_path / "l", fake, items)
    client.clock = lambda: 1060.0
    with pytest.raises(er.LimitError, match="time"):
        go(client, items)
    assert fake.seen == []


@pytest.mark.parametrize(("tin", "tout"), [(5, None), (None, 2)])
def test_partial_usage_keeps_the_known_part(
    tmp_path: Path, tin: int | None, tout: int | None
) -> None:
    answer = reply('{"triples": []}')
    answer.usage.prompt_tokens, answer.usage.completion_tokens = tin, tout
    items = [er.Item("eval", "A", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(lambda k: answer), items)
    go(client, items)
    totals = ledger.totals()
    assert totals["input_tokens"] + totals["output_tokens"] == (tin or 0) + (tout or 0)
    assert totals["unknown_usage"] == 1
    assert ledger.charged() == ledger.sent[1]["reserved"]


def test_client_with_hidden_retries_is_refused(tmp_path: Path) -> None:
    items = er.schedule("eval", ["s1"], 1, 0)
    ledger = er.Ledger(tmp_path / "l", "x", items)
    with pytest.raises(er.LimitError, match="retries"):
        er.CountingClient(openai.OpenAI(api_key="x", base_url="http://x"), ledger, PROTOCOL)


def test_scoring_checks_the_frozen_grid(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 2, 0)
    ledger, client = start(tmp_path / "l", Fake(), items)
    go(client, items)
    assert len(er.predictions(ledger, "eval", IDS, 2)) == 6
    for ids, repeats in ((IDS[:1], 2), (IDS, 1), (IDS, 3), ([*IDS, "s1"], 2)):
        with pytest.raises(ValueError):
            er.predictions(ledger, "eval", ids, repeats)


def test_swapped_inputs_are_rejected(tmp_path: Path) -> None:
    items = er.schedule("eval", IDS, 1, 0)
    fake = Fake()
    _, client = start(tmp_path / "l", fake, items)
    swapped = {"s1": TEXTS["s2"], "s2": TEXTS["s1"]}
    client.ledger.hash = er.protocol_hash(PROTOCOL, swapped, PREDICATES, CONFIGS, SETTINGS)
    with pytest.raises(ValueError, match="another ID"):
        er.run(items, swapped, PREDICATES, client, CONFIGS, SETTINGS)
    assert fake.seen == []


@pytest.mark.parametrize(
    "raised",
    [
        {"max_total_tokens": 100_007},
        {"max_requests": 101},
        {"max_seconds": 61},
        {"quota_remaining": "none"},
        {"past_bound": -1},
        {"max_stage_tokens": {"A": 100_001}},
    ],
)
def test_ceilings_cannot_be_raised_on_resume(tmp_path: Path, raised: dict[str, Any]) -> None:
    items = er.schedule("eval", IDS, 1, 0)
    _, client = start(tmp_path / "l", Fake(), items)
    go(client, items)
    start(tmp_path / "l", Fake(), items, max_requests=50)
    with pytest.raises(er.LimitError, match="resume"):
        start(tmp_path / "l", Fake(), items, **raised)


@pytest.mark.parametrize("mutation", ["swap", "running", "request"])
def test_reload_rejects_altered_results(tmp_path: Path, mutation: str) -> None:
    items = er.schedule("eval", ["s1"], 2, 0)
    _, client = start(tmp_path / "l", Fake(), items)
    go(client, items)
    rows = [json.loads(x) for x in (tmp_path / "l").read_text().splitlines()]
    c = [r for r in rows if r["type"] == "result" and r["item"][1] == "C"]
    if mutation == "swap":
        c[0]["item"], c[1]["item"] = c[1]["item"], c[0]["item"]
    elif mutation == "running":
        c[0]["result"]["status"] = "running"
    else:
        c[0]["requests"] = []
    (tmp_path / "l").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError):
        start(tmp_path / "l", Fake(), items)


def test_no_quota_is_explicit_and_zero_usage_is_unknown(tmp_path: Path) -> None:
    answer = reply('{"triples": []}')
    answer.usage.prompt_tokens = answer.usage.completion_tokens = 0
    items = [er.Item("eval", "A", 1, "s1")]
    ledger, client = start(tmp_path / "l", Fake(lambda k: answer), items, quota_remaining="none")
    go(client, items)
    assert ledger.totals()["unknown_usage"] == 1
    assert ledger.charged() == ledger.sent[1]["reserved"]
