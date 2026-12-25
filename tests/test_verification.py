"""Tests for the batched verifier. A fake client replaces the real API."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, cast

import openai
import pytest
from openai import OpenAI

from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.extraction_types import (
    Chunk,
    ExtractionResult,
    Status,
    Triple,
    make_triple_id,
)
from motallebzadeh_nir.verification import (
    RejectKind,
    VerifierParseError,
    parse_decisions,
    verify_chunk,
)
from motallebzadeh_nir.verification_types import Decision

SOURCE = "Marie Curie was born in Warsaw and worked in Paris."
CHUNK = Chunk(document_id="doc1", chunk_id="c1", text=SOURCE)


def response(content: str, finish: str = "stop", tokens: tuple[int, int] | None = (10, 5)) -> Any:
    usage = None
    if tokens is not None:
        usage = SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1])
    choice = SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish)
    return SimpleNamespace(choices=[choice], usage=usage)


class FakeCompletions:
    def __init__(self, replies: list[Any]) -> None:
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def make_client(replies: list[Any]) -> tuple[OpenAI, FakeCompletions]:
    completions = FakeCompletions(replies)
    fake = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return cast(OpenAI, fake), completions


def settings() -> Settings:
    return Settings(llm_base_url="http://fake")


def triple(subject: str, predicate: str, obj: str) -> Triple:
    return Triple(
        triple_id=make_triple_id("doc1", subject, predicate, obj),
        document_id="doc1",
        subject=subject,
        predicate=predicate,
        object=obj,
    )


def extraction(triples: list[Triple]) -> ExtractionResult:
    return ExtractionResult(
        document_id="doc1",
        chunk_id="c1",
        model_id="extractor",
        status=Status.OK,
        triples=triples,
    )


def answer(*entries: dict[str, Any]) -> str:
    return json.dumps({"decisions": list(entries)})


def test_supported_relation_enters_verified_graph() -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    result_in = extraction([born])
    before = result_in.model_dump()
    reply = answer(
        {
            "id": born.triple_id,
            "decision": "supported",
            "evidence": "born in Warsaw",
        }
    )
    client, completions = make_client([response(reply)])

    record = verify_chunk(client, CHUNK, result_in, settings())

    result = record.result
    assert result.status is Status.OK
    assert [t.triple_id for t in result.verified_triples] == [born.triple_id]
    assert len(result.decisions) == 1
    assert result.decisions[0].decision is Decision.SUPPORTED
    assert result.decisions[0].call_id == result.calls[0].call_id
    assert result.calls[0].node == "verifier"
    assert len(completions.calls) == 1
    assert result_in.model_dump() == before  # the input graph is unchanged


def test_empty_input_makes_no_call() -> None:
    client, completions = make_client([])

    record = verify_chunk(client, CHUNK, extraction([]), settings())

    assert record.result.status is Status.OK
    assert record.result.n_input == 0
    assert record.result.verified_triples == []
    assert record.result.decisions == []
    assert record.result.calls == []
    assert completions.calls == []


def test_contradicted_relation_stays_in_log_only() -> None:
    right = triple("Marie Curie", "born in", "Warsaw")
    wrong = triple("Marie Curie", "born in", "Paris")
    reply = answer(
        {
            "id": right.triple_id,
            "decision": "supported",
            "evidence": "born in Warsaw",
        },
        {
            "id": wrong.triple_id,
            "decision": "unsupported",
            "evidence": None,
        },
    )
    client, _ = make_client([response(reply)])

    record = verify_chunk(client, CHUNK, extraction([right, wrong]), settings())

    result = record.result
    assert result.status is Status.OK
    assert [t.triple_id for t in result.verified_triples] == [right.triple_id]
    by_id = {d.triple_id: d for d in result.decisions}
    assert by_id[wrong.triple_id].decision is Decision.UNSUPPORTED
    assert set(by_id) == {right.triple_id, wrong.triple_id}  # every triple is accounted for


def test_insufficient_evidence_is_uncertain_and_not_verified() -> None:
    vague = triple("Marie Curie", "won", "Nobel Prize")
    reply = answer(
        {
            "id": vague.triple_id,
            "decision": "uncertain",
            "evidence": None,
        }
    )
    client, _ = make_client([response(reply)])

    record = verify_chunk(client, CHUNK, extraction([vague]), settings())

    result = record.result
    assert result.status is Status.OK
    assert result.verified_triples == []
    assert result.decisions[0].decision is Decision.UNCERTAIN
    assert result.n_input == 1


def test_more_than_ten_triples_are_split_into_batches() -> None:
    many = [triple("Marie Curie", "related to", f"thing {i}") for i in range(12)]

    def unsure(batch: list[Triple]) -> str:
        return answer(
            *[{"id": t.triple_id, "decision": "uncertain", "evidence": None} for t in batch]
        )

    client, completions = make_client([response(unsure(many[:10])), response(unsure(many[10:]))])

    record = verify_chunk(client, CHUNK, extraction(many), settings())

    result = record.result
    assert result.status is Status.OK
    assert len(completions.calls) == 2
    assert [c.n_triples for c in result.calls] == [10, 2]
    assert len(result.decisions) == 12
    first_prompt = completions.calls[0]["messages"][1]["content"]
    assert many[0].triple_id in first_prompt
    assert many[10].triple_id not in first_prompt  # a request holds only its own batch


def test_invalid_answer_after_retry_fails_without_a_graph() -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    client, completions = make_client([response("not json"), response("still not json")])

    record = verify_chunk(client, CHUNK, extraction([born]), settings())

    result = record.result
    assert result.status is Status.FAILED
    assert result.error is not None
    assert result.verified_triples == []
    assert result.decisions == []
    assert len(completions.calls) == 2
    assert [c.is_retry for c in result.calls] == [False, True]
    assert all(c.node == "verifier" for c in result.calls)


def test_whitespace_only_evidence_is_rejected() -> None:
    # A quote of only a space and a tab normalises to "", which matches every source.
    born = triple("Marie Curie", "born in", "Warsaw")
    raw = answer({"id": born.triple_id, "decision": "supported", "evidence": " \t"})
    with pytest.raises(VerifierParseError) as caught:
        parse_decisions(raw, [born.triple_id], SOURCE)
    assert caught.value.kind is RejectKind.BAD_EVIDENCE


def test_chunk_with_whitespace_only_evidence_fails_and_nothing_is_verified() -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    reply = answer({"id": born.triple_id, "decision": "supported", "evidence": " \t"})
    client, _ = make_client([response(reply)])

    record = verify_chunk(client, CHUNK, extraction([born]), settings(), max_format_repairs=0)

    assert record.result.status is Status.FAILED
    assert record.failure_kind == "bad_evidence"
    assert record.result.verified_triples == []


def test_empty_candidate_set_makes_no_call_and_costs_zero() -> None:
    client, completions = make_client([])
    record = verify_chunk(client, CHUNK, extraction([]), settings())
    assert record.result.status is Status.OK
    assert completions.calls == []
    assert (record.result.usage.input_tokens, record.result.usage.output_tokens) == (0, 0)


def test_kept_triple_carries_the_verified_quote() -> None:
    made = triple("Marie Curie", "born in", "Warsaw")
    bad = extraction([made.model_copy(update={"evidence": "from A"})])
    answer = {"id": bad.triples[0].triple_id, "decision": "supported", "evidence": CHUNK.text}
    client, _ = make_client([response(json.dumps({"decisions": [answer]}))])
    result = verify_chunk(client, CHUNK, bad, settings()).result
    assert result.verified_triples[0].evidence == CHUNK.text


def test_transport_error_is_retried_like_in_b() -> None:
    data = extraction([triple("Paris", "capital", "France")])
    answer = {"id": data.triples[0].triple_id, "decision": "uncertain", "evidence": None}
    error = openai.APIConnectionError(request=cast(Any, None))
    client, completions = make_client([error, response(json.dumps({"decisions": [answer]}))])
    result = verify_chunk(client, CHUNK, data, settings()).result
    assert result.status is Status.OK
    assert len(completions.calls) == 2
    assert result.usage_complete is False


def one(t: Triple, decision: str = "uncertain", evidence: str | None = None) -> dict[str, Any]:
    return {"id": t.triple_id, "decision": decision, "evidence": evidence}


def test_success_after_timeout_is_marked_as_a_retry() -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    error = openai.APIConnectionError(request=cast(Any, None))
    client, _ = make_client([error, response(answer(one(born)))])
    result = verify_chunk(client, CHUNK, extraction([born]), settings()).result
    assert [c.is_retry for c in result.calls] == [False, True]


def test_later_batch_failure_keeps_earlier_decisions() -> None:
    many = [triple("Marie Curie", "related to", f"thing {i}") for i in range(11)]
    first = answer(*[one(t) for t in many[:10]])
    client, _ = make_client([response(first), response("bad"), response("bad")])
    result = verify_chunk(client, CHUNK, extraction(many), settings()).result
    assert (result.status, result.partial) == (Status.FAILED, True)
    assert len(result.decisions) == 10
    assert result.verified_triples == []


def test_one_repair_recovers() -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    client, _ = make_client([response("bad"), response(answer(one(born)))])
    result = verify_chunk(client, CHUNK, extraction([born]), settings()).result
    assert (result.status, result.partial) == (Status.OK, False)


@pytest.mark.parametrize("case", ["repeated", "missing", "extra"])
def test_decision_ids_must_match_exactly(case: str) -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    other = triple("Marie Curie", "worked in", "Paris")
    entries = {
        "repeated": [one(born), one(born)],
        "missing": [],
        "extra": [one(born), one(other)],
    }[case]
    with pytest.raises(VerifierParseError):
        parse_decisions(answer(*entries), [born.triple_id], SOURCE)


@pytest.mark.parametrize("evidence", ["A invented this", None])
def test_supported_without_a_real_quote_fails(evidence: str | None) -> None:
    born = triple("Marie Curie", "born in", "Warsaw")
    client, _ = make_client([response(answer(one(born, "supported", evidence)))] * 2)
    result = verify_chunk(client, CHUNK, extraction([born]), settings()).result
    assert result.status is Status.FAILED
    assert result.verified_triples == []
