"""B and C share one rule definition and accept evidence in the same way (issue #42)."""

import hashlib
import json
from pathlib import Path

import pytest

from motallebzadeh_nir.extraction import ExtractionConfig, ParseError
from motallebzadeh_nir.extraction_types import make_triple_id
from motallebzadeh_nir.one_call import parse_one_call
from motallebzadeh_nir.verification import SYSTEM_PROMPT, VerifierParseError, parse_decisions
from motallebzadeh_nir.verification_types import EVIDENCE_RULES, DecisionRecord

SOURCE = "Paris is the capital of France."
ID = make_triple_id("d1", "Paris", "capital", "France")
B_PROMPT = ExtractionConfig.from_yaml(Path("configs/one-call-control-dev.yaml")).system_prompt()


def test_one_rule_definition_and_no_reason() -> None:
    for prompt in (B_PROMPT, SYSTEM_PROMPT):
        assert EVIDENCE_RULES in prompt
        assert "reason" not in prompt.lower()
        assert "{evidence_rules}" not in prompt


@pytest.mark.parametrize(
    ("evidence", "ok"),
    [
        (SOURCE, True),
        ("capital  of\nFrance", True),
        ("", False),
        (" \t", False),
        (None, False),
        ("Paris is in Germany", False),
    ],
)
def test_both_methods_apply_the_same_quote_check(evidence: str | None, ok: bool) -> None:
    triple = {"subject": "Paris", "predicate": "capital", "object": "France"}
    b = json.dumps({"triples": [triple | {"evidence": evidence}]})
    c = json.dumps({"decisions": [{"id": ID, "decision": "supported", "evidence": evidence}]})
    if ok:
        assert len(parse_one_call("d1", b, SOURCE)) == 1
        assert len(parse_decisions(c, [ID], SOURCE)) == 1
        return
    with pytest.raises(ParseError):
        parse_one_call("d1", b, SOURCE)
    with pytest.raises(VerifierParseError):
        parse_decisions(c, [ID], SOURCE)


@pytest.mark.parametrize("label", ["unsupported", "uncertain"])
def test_contradicted_and_ambiguous_need_no_quote(label: str) -> None:
    raw = json.dumps({"decisions": [{"id": ID, "decision": label, "evidence": None}]})
    assert parse_decisions(raw, [ID], SOURCE)[0].decision.value == label


def test_v1_decision_with_reason_is_still_readable() -> None:
    row = {
        "document_id": "d1",
        "chunk_id": "d1",
        "triple_id": ID,
        "decision": "uncertain",
        "reason": "v1 text",
        "call_id": "x",
    }
    assert DecisionRecord.model_validate(row).reason == "v1 text"


def test_prompt_hashes_are_pinned() -> None:
    doc = Path("docs/verification-rules-v2.md").read_text(encoding="utf-8")
    for prompt in (B_PROMPT, SYSTEM_PROMPT):
        assert hashlib.sha256(prompt.encode()).hexdigest() in doc
