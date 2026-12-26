import csv
import runpy
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from motallebzadeh_nir.extraction_types import Status, Usage
from motallebzadeh_nir.verification_types import CallRecord, VerificationResult

ROOT = Path(__file__).parents[1]
DEV = ROOT / "scripts" / "dev"
known_usage = runpy.run_path(str(DEV / "usage.py"))["known_usage"]
macro = runpy.run_path(str(DEV / "metrics.py"))["macro"]
check_record = runpy.run_path(str(DEV / "audit_c.py"))["check_record"]

KNOWN = Usage(input_tokens=12, output_tokens=6)


def serialized(*usages: Usage) -> dict[str, Any]:
    calls = [
        CallRecord(
            call_id=str(n),
            document_id="d",
            chunk_id="d",
            model_id="m",
            prompt_version="v1",
            n_triples=1,
            attempt=1,
            is_retry=False,
            usage=usage,
            outcome="ok",
        )
        for n, usage in enumerate(usages)
    ]
    return VerificationResult(
        document_id="d",
        chunk_id="d",
        model_id="m",
        prompt_version="v1",
        status=Status.FAILED,
        error="x",
        n_input=1,
        calls=calls,
        usage=Usage(),
        usage_complete=False,
    ).model_dump(mode="json")


@pytest.mark.parametrize(
    ("usages", "expected"),
    [
        ((), (0, 0, 0)),
        ((KNOWN, Usage()), (12, 6, 1)),
        ((Usage(), KNOWN), (12, 6, 1)),
        ((Usage(input_tokens=5),), (5, 0, 1)),
    ],
)
def test_verifier_usage_is_counted_per_call(
    usages: tuple[Usage, ...], expected: tuple[int, int, int]
) -> None:
    assert known_usage(serialized(*usages)) == expected


def test_table_is_reproduced_from_published_counts() -> None:
    with (ROOT / "results" / "dev-v1" / "rows.csv").open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    expected = {
        "A": (0.4889, 0.3917, 0.4240),
        "B": (0.5056, 0.3972, 0.4340),
        "C": (0.5056, 0.3917, 0.4295),
    }
    for method, values in expected.items():
        mine = [r for r in rows if r["method"] == method]
        assert len(mine) == 30
        assert tuple(round(v, 4) for v in macro(mine)) == values


TRIPLES = [
    {"triple_id": i, "subject": "s", "predicate": "p", "object": i, "evidence": "q"}
    for i in ("1", "2")
]
A_ROW = {"document_id": "d", "chunk_id": "d", "triples": TRIPLES}
LINK = {"document_id": "d", "chunk_id": "d", "call_id": "k"}
TEXT = "Here is a   quote."
C_ROW = {
    "calls": [{**LINK, "outcome": "ok", "n_triples": 2}],
    "document_id": "d",
    "chunk_id": "d",
    "a_run_id": "run",
    "status": "ok",
    "n_input": 2,
    "decisions": [
        {**LINK, "triple_id": "1", "decision": "supported", "evidence": "a quote"},
        {**LINK, "triple_id": "2", "decision": "uncertain", "evidence": None},
    ],
    "verified_triples": [TRIPLES[0]],
}


def test_valid_record_passes() -> None:
    check_record(A_ROW, "run", C_ROW, TEXT)


@pytest.mark.parametrize(
    "broken",
    [
        lambda c: c.update(a_run_id="other"),
        lambda c: c.update(document_id="other"),
        lambda c: c.update(status="failed"),
        lambda c: c.update(n_input=1),
        lambda c: c["decisions"].pop(),
        lambda c: c["decisions"].append(c["decisions"][0]),
        lambda c: c["decisions"].append(dict(c["decisions"][0], triple_id="3")),
        lambda c: c["decisions"][1].update(document_id="other"),
        lambda c: c.update(verified_triples=[]),
        lambda c: c.update(verified_triples=list(TRIPLES)),
        lambda c: c["verified_triples"][0].update(object="changed"),
        lambda c: c["decisions"][0].update(evidence="fabricated"),
        lambda c: c["decisions"][0].update(evidence="   "),
        lambda c: c["decisions"][0].update(evidence=None),
        lambda c: c["decisions"][1].update(decision="maybe"),
        lambda c: c["decisions"][1].pop("call_id"),
        lambda c: c["decisions"][1].update(call_id="foreign"),
        lambda c: c["decisions"][1].update(chunk_id="other"),
        lambda c: c["calls"][0].update(outcome="truncated"),
        lambda c: c["calls"][0].update(document_id="other"),
        lambda c: c["calls"][0].update(n_triples=1),
    ],
)
def test_invalid_records_are_rejected(broken: Any) -> None:
    record = deepcopy(C_ROW)
    broken(record)
    with pytest.raises(ValueError, match=":"):
        check_record(A_ROW, "run", record, TEXT)


check_case = runpy.run_path(str(DEV / "scorer_check.py"))["check_case"]
GOLD = [{"sub": "a", "rel": "r", "obj": "b"}]
PRED = [{"subject": "a", "predicate": "r", "object": "b"}]
CASE = {
    "id": "d",
    "sent": TEXT,
    "gt_triples": [["a", "r", "b"]],
    "llm_triples": [["a", "r", "b"]],
    "filtered_llm_triples": [["a", "r", "b"]],
}


def test_current_scorer_case_passes() -> None:
    check_case(CASE, TEXT, GOLD, PRED)


@pytest.mark.parametrize("field", ["sent", "gt_triples", "llm_triples", "filtered_llm_triples"])
def test_stale_scorer_case_is_rejected(field: str) -> None:
    with pytest.raises(ValueError, match="stale"):
        check_case({**CASE, field: []}, TEXT, GOLD, PRED)


def test_saved_result_without_current_predictions_is_rejected() -> None:
    with pytest.raises(ValueError, match="stale"):
        check_case(CASE, TEXT, GOLD, [])
