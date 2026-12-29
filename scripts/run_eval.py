"""Live run of the frozen evaluation: a dev pilot first, then the held-out sentences.

    uv run --with-requirements scripts/dev/requirements-kggen.txt --with nltk \
        python scripts/run_eval.py pilot      # then: full

Run the same command again to resume. After an interruption inside a row, add
--reconcile "what happened"; the old requests stay in the usage log.
"""

import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from motallebzadeh_nir import eval_runner as er
from motallebzadeh_nir.config import Settings, load_settings
from motallebzadeh_nir.eval_data import EvalData, load
from motallebzadeh_nir.extraction import ExtractionConfig, build_client
from motallebzadeh_nir.window import allowed

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "dev"))
from eval_report import report  # noqa: E402
from kggen_adapter import graphs  # noqa: E402

REPO = Path("data/raw/Text2KGBench")
FATAL = ("AuthenticationError", "PermissionDeniedError", "NotFoundError")
MAX_ERRORS_IN_A_ROW = 5


class LiveClient(er.CountingClient):
    """Adds the time window and a stop when the API itself is not working.

    Without the stop, a wrong key or a VPN that is off would mark every sentence as failed.
    """

    errors = 0

    def reserve(self, kwargs: dict[str, Any]) -> tuple[int, int]:
        assert self.item is not None
        window = self.protocol["window"]
        # A new row needs room to finish; a started row may use the rest of the window.
        margin = 0 if self.ledger.requests_of(self.item) else window["row_margin_minutes"]
        if not allowed(self.clock(), window, margin):
            raise er.LimitError("Moscow working hours: run the same command later")
        return super().reserve(kwargs)

    def _watch(self, call: Callable[[], Any]) -> Any:
        try:
            response = call()
        except (er.LimitError, er.ItemLimitError):
            raise
        except Exception as error:
            self.errors += 1
            name = type(error).__name__
            if name in FATAL or self.errors >= MAX_ERRORS_IN_A_ROW:
                self.stopped = er.LimitError(f"API not working ({name}): check .env and VPN")
                raise self.stopped from error
            raise
        self.errors = 0
        return response

    def create(self, **kwargs: Any) -> Any:
        parent = super()
        return self._watch(lambda: parent.create(**kwargs))

    def guarded(self, send: Callable[[], Any], *args: Any) -> Any:
        parent = super()
        return self._watch(lambda: parent.guarded(send, *args))


def code_id() -> str:
    """Identifies the code and configuration; results may be committed without changing it."""

    def git(*cmd: str) -> str:
        return subprocess.check_output(["git", *cmd], text=True).strip()

    if git("status", "--porcelain", "src", "scripts", "configs"):
        raise SystemExit("Commit the changes in src, scripts and configs first.")
    trees = [git("rev-parse", f"HEAD:{name}") for name in ("src", "scripts", "configs")]
    return er.digest(trees)


def pilot_problems(ledger: er.Ledger, items: list[er.Item]) -> list[str]:
    problems = []
    if any(i not in ledger.results for i in items):
        problems.append("some rows are missing")
    for item, row in ledger.results.items():
        result = row["result"]
        if str(result.get("error") or "").startswith("api_error"):
            problems.append(f"API error in {item.method} {item.sentence_id}")
        if item.method == "D" and result["outcome"] == "failed":
            problems.append(f"KGGen failed on {item.sentence_id}: {result.get('error')}")
    if not any(i.method == "D" and ledger.requests_of(i) for i in items):
        problems.append("KGGen sent no request through the guard")
    if ledger.totals()["unknown_usage"]:
        problems.append("some requests have unknown usage: check the gateway reply")
    return problems


def execute(
    mode: str,
    protocol: dict[str, Any],
    data: EvalData,
    settings: Settings,
    api: Any,
    make_generate: Callable[[er.CountingClient], Callable[[str], Any]],
    folder: Path,
    out: Path,
    note: str | None = None,
    clock: Callable[[], float] = time.time,
) -> list[str]:
    """Run or resume one mode, then score it. Returns the pilot problems (empty for full)."""
    configs = {m: ExtractionConfig.from_yaml(Path(protocol[f"{m.lower()}_config"])) for m in "AB"}
    items = er.schedule(
        protocol["split"], sorted(data.texts), protocol["repeats"], protocol["kggen_repeats"]
    )
    folder.mkdir(parents=True, exist_ok=True)
    mark = er.protocol_hash(protocol, data.texts, data.predicates, configs, settings)
    ledger = er.Ledger(folder / "ledger.jsonl", mark, items)
    if note is not None:
        for item in items:
            if ledger.open_requests(item):
                ledger.reconcile(item, note)
    client = LiveClient(api, ledger, protocol, clock)
    er.run(items, data.texts, data.predicates, client, configs, settings)
    er.run_kggen(items, data.texts, client, make_generate(client), graphs)
    report(ledger, data, protocol, REPO, out, folder / "score")
    problems = pilot_problems(ledger, items) if mode == "pilot" else []
    summary = {
        "mode": mode,
        "protocol_hash": mark,
        "rows": dict(Counter(i.method for i in ledger.results)),
        "usage": ledger.totals(),
        "passed": not problems,
        "problems": problems,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pilot", "full"])
    parser.add_argument("--reconcile", metavar="NOTE")
    args = parser.parse_args()
    protocol = yaml.safe_load(Path("configs/eval-protocol.yaml").read_text())
    if protocol["status"] != "go":
        raise SystemExit("The protocol has no GO.")
    code = code_id()
    if not allowed(time.time(), protocol["window"], protocol["window"]["row_margin_minutes"]):
        raise SystemExit("Moscow working hours: run outside them. Nothing was sent.")
    out = Path("results/eval-live") / args.mode
    if args.mode == "pilot":
        protocol |= {"split": "dev", "repeats": 1}
    else:
        check = Path("results/eval-live/pilot/summary.json")
        passed = check.exists() and json.loads(check.read_text())
        if not passed or not passed["passed"] or passed.get("code") != code:
            raise SystemExit("Run a passing pilot with this code first.")
    data = load(Path(protocol["manifest"]), REPO, protocol["split"])
    if args.mode == "pilot":  # one development sentence per ontology
        first: dict[str, str] = {}
        for key in sorted(data.texts):
            first.setdefault(data.texts[key]["ontology"], key)
        keep = set(first.values())
        data = EvalData(
            {k: v for k, v in data.texts.items() if k in keep},
            data.predicates,
            {k: v for k, v in data.groups.items() if k in keep},
            [r for r in data.references if r["id"] in keep],
        )
    settings = load_settings()
    api = build_client(settings)

    def make_generate(client: er.CountingClient) -> Callable[[str], Any]:
        from kggen_guard import generator  # needs kg_gen and dspy

        return generator(  # type: ignore[no-any-return]
            client,
            "openai/" + protocol["model"],
            seed=protocol["seeds"][0],
            api_key=settings.llm_api_key.get_secret_value(),
            api_base=settings.llm_base_url,
            temperature=protocol["temperature"],
            max_tokens=protocol["max_tokens"],
        )

    folder = Path("data/eval_runs") / f"{args.mode}-{code}"
    try:
        execute(
            args.mode, protocol, data, settings, api, make_generate, folder, out, args.reconcile
        )
    except er.LimitError as stop:
        raise SystemExit(f"Stopped, progress is saved: {stop}") from stop
    summary = json.loads((out / "summary.json").read_text())
    (out / "summary.json").write_text(json.dumps(summary | {"code": code}, indent=2) + "\n")


if __name__ == "__main__":
    main()
