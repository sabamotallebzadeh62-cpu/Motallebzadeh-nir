"""Resume-safe scheduling and accounting for the held-out evaluation (#46).

There is no live entry point: the client is injected, and the command line only writes a
dry schedule. Every result is keyed by protocol hash, split, method, repeat and sentence ID.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple, cast

import yaml
from openai import OpenAI

from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.extraction import ExtractionConfig, extract
from motallebzadeh_nir.extraction_types import Chunk, ExtractionResult
from motallebzadeh_nir.one_call import parse_one_call
from motallebzadeh_nir.verification import PROMPT_VERSION, SYSTEM_PROMPT, verify_chunk


class Item(NamedTuple):
    split: str
    method: str
    repeat: int
    sentence_id: str


class LimitError(RuntimeError):
    """A request, token or time limit was reached; nothing more is sent."""


def ceilings(protocol: dict[str, Any]) -> dict[str, Any]:
    return {k: protocol[k] for k in (*CEILINGS, "past_bound")}


def check_ceilings(first: dict[str, Any], protocol: dict[str, Any]) -> None:
    """A resumed run may lower a ceiling, never raise it."""

    def number(value: Any) -> float:
        return float("inf") if value in (None, "none") else value

    for key in CEILINGS:
        old, new = first[key], protocol[key]
        if key == "max_stage_tokens":
            if "none" in (old, new):
                raised = new == "none" and old != "none"
            else:
                raised = any(v > old.get(k, 0) for k, v in new.items())
        else:
            raised = number(new) > number(old)
        if raised:
            raise LimitError(f"ceiling raised on resume: {key}")
    if number(protocol["past_bound"]) < number(first["past_bound"]):
        raise LimitError("past usage bound lowered on resume")


class ItemLimitError(RuntimeError):
    """One D sentence used up its requests or time: it fails, the run goes on."""


def schedule(split: str, ids: list[str], repeats: int, kggen_repeats: int) -> list[Item]:
    """A, B, C for every sentence and repeat (A before its C), then KGGen (D)."""
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate sentence IDs")
    items = [Item(split, m, r, i) for r in range(1, repeats + 1) for i in ids for m in "ABC"]
    return items + [Item(split, "D", r, i) for r in range(1, kggen_repeats + 1) for i in ids]


def fingerprint(protocol: dict[str, Any], inputs: list[dict[str, str]], extra: list[str]) -> str:
    blob = json.dumps([protocol, inputs, extra], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def protocol_hash(
    protocol: dict[str, Any],
    texts: dict[str, dict[str, str]],
    predicates: dict[str, list[str]],
    configs: dict[str, ExtractionConfig],
    settings: Settings,
) -> str:
    """Everything that can change an answer: settings, model, seed, prompts and inputs.

    Run-wide ceilings and past spend are left out; the ledger stores them and refuses increases.
    """
    protocol = {
        k: v for k, v in protocol.items() if k not in (*CEILINGS, "past_tokens", "past_bound")
    }
    extra = [
        settings.extractor_model,
        str(settings.seed),
        SYSTEM_PROMPT,
        PROMPT_VERSION,
        configs["A"].system_prompt(),
        configs["B"].system_prompt(),
        json.dumps(predicates, sort_keys=True),
    ]
    return fingerprint(protocol, [texts[i] for i in sorted(texts)], extra)


def check_inputs(rows: list[dict[str, str]], expected: set[str]) -> None:
    """Only id, text and ontology may reach a method, so gold cannot reach a prompt."""
    for row in rows:
        if set(row) != {"id", "text", "ontology"}:
            raise ValueError(f"unexpected fields in input: {sorted(row)}")
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)) or set(ids) != expected:
        raise ValueError("inputs have duplicate, missing or extra IDs")


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


CEILINGS = (
    "max_requests",
    "max_total_tokens",
    "max_stage_tokens",
    "max_seconds",
    "quota_remaining",
)
FINAL = ("ok", "failed")


class Ledger:
    """Append-only JSONL: one 'sent' and 'reply' line per request, one 'result' per item."""

    def __init__(self, path: Path, protocol_hash: str, items: list[Item]) -> None:
        self.path, self.hash = path, protocol_hash
        self.results: dict[Item, dict[str, Any]] = {}
        self.sent: dict[int, dict[str, Any]] = {}
        self.started_at: float | None = None
        self.limits: dict[str, Any] | None = None  # ceilings of the first request
        self.reconciled: dict[Item, int] = {}  # requests an operator has accounted for
        self.replies: dict[int, dict[str, Any]] = {}
        planned = set(items)
        for line in path.read_text().splitlines() if path.exists() else []:
            row = json.loads(line)  # a damaged line stops the run for a manual check
            if row["protocol"] != self.hash:
                raise ValueError("ledger belongs to another protocol")
            if row["type"] == "start":
                if self.started_at is not None:
                    raise ValueError("ledger has two start times")
                self.started_at, self.limits = row["at"], row["limits"]
            elif row["type"] == "reconcile":
                self.reconciled[Item(*row["item"])] = row["requests"]
            elif row["type"] == "sent":
                if row["request"] in self.sent:
                    raise ValueError(f"duplicate request: {row['request']}")
                self.sent[row["request"]] = row
            elif row["type"] == "reply":
                if row["request"] not in self.sent or row["request"] in self.replies:
                    raise ValueError(f"duplicate or unmatched reply: {row['request']}")
                self.replies[row["request"]] = row
            else:
                item = Item(*row["item"])
                if item not in planned or item in self.results:
                    raise ValueError(f"duplicate or unplanned result: {tuple(item)}")
                self.results[item] = row
        for item, row in self.results.items():
            result = row["result"]
            if result.get("status") not in FINAL:
                raise ValueError(f"result is not final: {tuple(item)}")
            if result.get("document_id", result.get("id")) != item.sentence_id:
                raise ValueError(f"result of another sentence: {tuple(item)}")
            if row["requests"] != self.requests_of(item):
                raise ValueError(f"result does not match its requests: {tuple(item)}")
            if item.method == "C" and row["parent"] != self.parent_of(item):
                raise ValueError(f"C result has another A parent: {tuple(item)}")

    def requests_of(self, item: Item) -> list[int]:
        return [n for n, row in self.sent.items() if Item(*row["item"]) == item]

    def finish(self, item: Item, parent: str | None, result: dict[str, Any]) -> None:
        requests = self.requests_of(item)
        self.results[item] = self.write(
            "result", item=item, parent=parent, requests=requests, result=result
        )

    def open_requests(self, item: Item) -> int:
        """Requests of an unfinished item that nobody has accounted for."""
        if item in self.results:
            return 0
        sent = sum(tuple(row["item"]) == item for row in self.sent.values())
        return sent - self.reconciled.get(item, 0)

    def reconcile(self, item: Item, note: str) -> None:
        """Operator decision to run an interrupted row again. Its old requests stay charged."""
        if not note.strip() or not self.open_requests(item):
            raise ValueError("needs a note and an interrupted row")
        count = sum(tuple(row["item"]) == item for row in self.sent.values())
        self.write("reconcile", item=item, requests=count, note=note)
        self.reconciled[item] = count

    def parent_of(self, item: Item) -> str:
        a = item._replace(method="A")
        return digest([a, self.results[a]["result"]])

    def write(self, kind: str, **fields: Any) -> dict[str, Any]:
        row = {"type": kind, "protocol": self.hash, **fields}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return row

    def totals(self) -> dict[str, int]:
        """A request without a reported count stays unknown; it is never counted as zero."""
        usage = [self.replies.get(n, {}) for n in self.sent]
        return {
            "requests": len(self.sent),
            "input_tokens": sum(u.get("input_tokens") or 0 for u in usage),
            "output_tokens": sum(u.get("output_tokens") or 0 for u in usage),
            "unknown_usage": sum(
                u.get("input_tokens") is None or u.get("output_tokens") is None for u in usage
            ),
        }

    def charged(self, stage: str | None = None) -> int:
        """Tokens held against a limit: reported usage, or the reservation if any is unknown."""
        total = 0
        for number, sent in self.sent.items():
            if stage is not None and sent["item"][1] != stage:
                continue
            reply = self.replies.get(number, {})
            used = reply.get("input_tokens"), reply.get("output_tokens")
            known = sum(x or 0 for x in used)
            total += max(known, sent["reserved"]) if None in used else known
        return total


def worst_case(kwargs: dict[str, Any]) -> int:
    """Upper bound for one request: one token per input byte, chat overhead, full output."""
    limit = kwargs.get("max_tokens")
    if not isinstance(limit, int) or limit <= 0:
        raise LimitError("request without an output limit")
    return limit + sum(len(m["content"].encode()) + 64 for m in kwargs["messages"])


class CountingClient:
    """Wraps the client so that every request is limited and logged, retries included."""

    def __init__(
        self,
        client: Any,
        ledger: Ledger,
        protocol: dict[str, Any],
        clock: Callable[[], float] = time.time,
    ) -> None:
        if getattr(client, "max_retries", 0) != 0:
            raise LimitError("the client retries by itself: set max_retries=0")
        self.client, self.ledger, self.protocol, self.clock = client, ledger, protocol, clock
        if ledger.limits is not None:
            check_ceilings(ledger.limits, protocol)
        self.item: Item | None = None
        self.stopped: LimitError | None = None  # a library may swallow the exception
        self.calls: list[dict[str, Any]] = []  # guarded library calls of the current item
        self.item_started = 0.0
        self.capped = False  # the current D sentence reached its own limit
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def check_tokens(self, need: int) -> None:
        past, quota = self.protocol["past_bound"], self.protocol["quota_remaining"]
        if past is None or past < self.protocol["past_tokens"]:
            raise LimitError("past usage is not reconciled or bounded")
        if quota is None:  # "none" states that no administrative quota applies
            raise LimitError("remaining quota is unknown")
        if past + self.ledger.charged() + need > self.protocol["max_total_tokens"]:
            raise LimitError("project token cap")
        if quota != "none" and self.ledger.charged() + need > quota:
            raise LimitError("gateway quota")
        assert self.item is not None
        stage = self.item.method
        if self.ledger.charged(stage) + need > self.protocol["max_stage_tokens"].get(stage, 0):
            raise LimitError(f"stage token limit: {stage}")

    def reserve(self, kwargs: dict[str, Any]) -> tuple[int, int]:
        """Check every limit and write the request to the ledger before it is sent."""
        used = self.ledger.totals()
        if used["requests"] >= self.protocol["max_requests"]:
            raise LimitError("request limit")
        need = worst_case(kwargs)
        assert self.item is not None
        # "none": the supervisor removed the token limit (29 December). Usage is still logged.
        if self.protocol["max_total_tokens"] != "none":
            self.check_tokens(need)
        # Wall time since the first request: a restart or a pause does not reset it.
        now = self.clock()
        started = now if self.ledger.started_at is None else self.ledger.started_at
        if now - started >= self.protocol["max_seconds"]:
            raise LimitError("time limit")
        if self.ledger.started_at is None:
            self.ledger.limits = ceilings(self.protocol)
            self.ledger.write("start", at=now, limits=self.ledger.limits)
            self.ledger.started_at = now
        number = len(self.ledger.sent) + 1
        settings = {k: v for k, v in kwargs.items() if k != "messages"}
        row = self.ledger.write(
            "sent", request=number, item=self.item, settings=settings, reserved=need, at=now
        )
        self.ledger.sent[number] = row
        return number, need

    def record(
        self, number: int, need: int, tin: int | None, tout: int | None, finish: str | None
    ) -> None:
        # 0/0 or a negative count is not a measurement: keep the reservation.
        if (tin == 0 and tout == 0) or (tin or 0) < 0 or (tout or 0) < 0:
            tin = tout = None
        reply = self.ledger.write(
            "reply", request=number, input_tokens=tin, output_tokens=tout, finish_reason=finish
        )
        self.ledger.replies[number] = reply
        if (tin or 0) + (tout or 0) > need:
            self.stopped = LimitError("reported usage is above the reservation")
            raise self.stopped

    def create(self, **kwargs: Any) -> Any:
        number, need = self.reserve(kwargs)
        response = self.client.chat.completions.create(**kwargs)
        usage = response.usage
        self.record(
            number,
            need,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
            response.choices[0].finish_reason if response.choices else None,
        )
        return response

    def guarded(
        self,
        send: Callable[[], Any],
        prompt: str | None,
        messages: list[dict[str, Any]] | None,
        max_tokens: int,
        used: dict[str, Any],
    ) -> Any:
        """One physical request of a library (KGGen through DSPy, fallbacks included)."""
        if self.stopped:
            raise self.stopped
        assert self.item is not None
        # Counted from the ledger, so a restart or reconciliation does not reset them.
        earlier = self.ledger.requests_of(self.item)
        started = self.ledger.sent[earlier[0]]["at"] if earlier else self.item_started
        too_many = len(earlier) >= self.protocol["max_kggen_requests_per_item"]
        too_long = self.clock() - started >= self.protocol["max_kggen_seconds_per_item"]
        if too_many or too_long:
            self.capped = True
            raise ItemLimitError("KGGen limit for this sentence")
        msgs = messages or [{"role": "user", "content": prompt}]
        try:
            if not all(isinstance(m.get("content"), str) for m in msgs):
                raise LimitError("cannot bound a request without plain text content")
            expected = {
                "model": self.protocol["model"],
                "temperature": self.protocol["temperature"],
                "seed": self.protocol["seeds"][self.item.repeat - 1],
            }
            if used != expected or max_tokens != self.protocol["max_tokens"]:
                raise LimitError(f"KGGen settings differ from the protocol: {used}")
            number, need = self.reserve({"messages": msgs, "max_tokens": max_tokens} | used)
        except LimitError as error:
            self.stopped = error
            raise
        call: dict[str, Any] = {"finish_reason": None}
        self.calls.append(call)
        response = send()
        usage = dict(response.usage or {})
        call["finish_reason"] = response.choices[0].finish_reason
        self.record(
            number,
            need,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            call["finish_reason"],
        )
        return response


def run(
    items: list[Item],
    texts: dict[str, dict[str, str]],
    predicates: dict[str, list[str]],
    client: CountingClient,
    configs: dict[str, ExtractionConfig],
    settings: Settings,
) -> None:
    """Run the missing A, B and C items. D (KGGen) runs in run_kggen."""
    protocol, ledger = client.protocol, client.ledger
    check_inputs(list(texts.values()), {i.sentence_id for i in items})
    if ledger.hash != protocol_hash(protocol, texts, predicates, configs, settings):
        raise ValueError("ledger fingerprint does not match these settings and inputs")
    if settings.extractor_model != protocol["model"]:
        raise ValueError("model differs from the protocol")
    settings = settings.model_copy(update={"llm_max_retries": protocol["transport_retries"]})
    shared = {k: protocol[k] for k in ("max_tokens", "temperature", "max_format_repairs")}
    if any(key != row["id"] for key, row in texts.items()):
        raise ValueError("an input is stored under another ID")
    seeds = protocol["seeds"]
    if len(set(seeds)) != len(seeds) or max(i.repeat for i in items) > len(seeds):
        raise ValueError("need one distinct seed for every repeat")
    for item in items:
        if item in ledger.results or item.method == "D":
            continue
        if ledger.open_requests(item):
            raise LimitError(f"interrupted row, reconcile before resuming: {tuple(item)}")
        client.item = item
        row = texts[item.sentence_id]
        chunk = Chunk(document_id=row["id"], chunk_id=row["id"], text=row["text"])
        api = cast(OpenAI, client)
        repeat_settings = settings.model_copy(update={"seed": seeds[item.repeat - 1]})
        parent = None
        if item.method == "C":
            a = ExtractionResult.model_validate(ledger.results[item._replace(method="A")]["result"])
            parent = ledger.parent_of(item)
            result: Any = verify_chunk(api, chunk, a, repeat_settings, **shared).result
        else:
            cfg = replace(
                configs[item.method],
                allowed_predicates=tuple(predicates[row["ontology"]]),
                **shared,
            )
            parser = parse_one_call if item.method == "B" else None
            result = extract(api, chunk, cfg, repeat_settings, parser).result
        ledger.finish(item, parent, result.model_dump(mode="json"))


def run_kggen(
    items: list[Item],
    texts: dict[str, dict[str, str]],
    client: CountingClient,
    generate: Callable[[str], tuple[list[list[str]], list[list[str]]]],
    adapt: Callable[[dict[str, Any]], dict[str, Any]],
) -> None:
    """Run the missing D items. Call after run(), which checks the ledger fingerprint.

    `generate` returns the triples before and after clustering and must send every model
    request through client.guarded. `adapt` is scripts/dev/kggen_adapter.graphs.
    """
    ledger = client.ledger
    check_inputs(list(texts.values()), {i.sentence_id for i in items})
    if any(key != row["id"] for key, row in texts.items()):
        raise ValueError("an input is stored under another ID")
    for item in items:
        if item.method != "D" or item in ledger.results:
            continue
        if ledger.open_requests(item):
            raise LimitError(f"interrupted row, reconcile before resuming: {tuple(item)}")
        client.item, client.calls = item, []
        client.item_started, client.capped = client.clock(), False
        record: dict[str, Any] = {"id": item.sentence_id, "status": "ok", "calls": client.calls}
        record["raw_triples"], record["triples"] = [], []
        try:
            record["raw_triples"], record["triples"] = generate(texts[item.sentence_id]["text"])
        except Exception as error:
            record["status"], record["error"] = "failed", f"{type(error).__name__}: {error}"
        if client.stopped:
            raise client.stopped
        if client.capped:  # also when the library swallowed the exception
            record["status"], record["error"] = "failed", "KGGen limit for this sentence"
            record["triples"] = []
        result = adapt(record) | {"error": record.get("error")}
        ledger.finish(item, None, result)


def check_result(item: Item, result: dict[str, Any]) -> list[dict[str, Any]]:
    """Triples to score, after checking identity, status and payload against each other."""
    wrong = ValueError(f"inconsistent result: {tuple(item)}")
    if result.get("document_id", result.get("id")) != item.sentence_id:
        raise wrong
    triples = result.get({"C": "verified_triples", "D": "clustered"}.get(item.method, "triples"))
    status = result.get("status")
    if status not in FINAL:
        raise wrong
    if item.method == "D":
        outcome = result.get("outcome")
        usable = outcome in ("ok", "valid_empty", "recovered")
        if outcome not in ("ok", "valid_empty", "recovered", "truncated", "failed"):
            raise wrong
        if status != ("ok" if usable else "failed"):
            raise wrong
        if (outcome == "ok" and not triples) or (outcome == "valid_empty" and triples != []):
            raise wrong
        if not usable and triples is not None:
            raise wrong
    if status == "failed":
        if triples:
            raise wrong
        return []
    if not isinstance(triples, list):
        raise wrong
    if any(t.get("document_id") != item.sentence_id for t in triples):
        raise wrong
    return triples


def predictions(
    ledger: Ledger, split: str, ids: list[str], repeats: int, kggen_repeats: int = 0
) -> dict[tuple[str, int], list[Any]]:
    """Scorer input per (method, repeat).

    The expected grid comes from the frozen split, IDs and repeats, not from the run.
    Missing, extra and duplicate keys are rejected.
    """
    expected = schedule(split, ids, repeats, kggen_repeats)
    seen = {i for i in ledger.results if kggen_repeats or i.method != "D"}
    extra = seen - set(expected)
    if extra:
        raise ValueError(f"results outside the grid: {len(extra)}")
    out: dict[tuple[str, int], list[Any]] = {}
    for item in expected:
        if item not in ledger.results:
            raise ValueError(f"incomplete coverage: {tuple(item)}")
        result = ledger.results[item]["result"]
        checked = check_result(item, result)
        status = result["outcome"] if item.method == "D" else result["status"]
        triples = [[t["subject"], t["predicate"], t["object"]] for t in checked]
        out.setdefault((item.method, item.repeat), []).append(
            {"id": item.sentence_id, "status": status, "triples": triples}
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the dry schedule. Makes no model call.")
    parser.add_argument("--protocol", type=Path, default=Path("configs/eval-protocol.yaml"))
    parser.add_argument("--out", type=Path, default=Path("results/eval-dry"))
    args = parser.parse_args()
    protocol = yaml.safe_load(args.protocol.read_text())
    ids = [f"synthetic_{n:03d}" for n in range(100)]
    items = schedule(protocol["split"], ids, protocol["repeats"], protocol["kggen_repeats"])
    args.out.mkdir(parents=True, exist_ok=True)
    rows = ["split,method,repeat,sentence_id", *(",".join(map(str, i)) for i in items)]
    (args.out / "schedule.csv").write_text("\n".join(rows) + "\n")

    def git(*cmd: str) -> str:
        return subprocess.check_output(["git", *cmd], text=True).strip()

    files = [args.protocol, *(Path(protocol[k]) for k in ("manifest", "a_config", "b_config"))]
    n_kggen = sum(i.method == "D" for i in items)
    log = [
        "Dry schedule, synthetic IDs, zero model calls.",
        f"revision: {git('rev-parse', 'HEAD')}",
        f"uncommitted code or config: {bool(git('status', '--porcelain', 'src', 'configs'))}",
        f"protocol status: {protocol['status']}",
        f"verifier prompt {PROMPT_VERSION}: {digest(SYSTEM_PROMPT)}",
        *(f"{p}: {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}" for p in files),
        f"rows: A/B/C {len(items) - n_kggen}, D {n_kggen}",
        "Rows are not API calls: retries add calls, batching and empty candidates change C.",
    ]
    (args.out / "log.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
