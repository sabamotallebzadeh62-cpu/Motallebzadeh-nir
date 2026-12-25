"""Batched verifier: check extracted triples against the source text they came from.

The verifier never raises for a bad model answer. It returns a VerificationResult that is
ok (every triple has exactly one decision) or failed with a reason. Only triples labelled
`supported` enter the verified graph; the others stay in the decision log unchanged.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from enum import StrEnum

import openai
from openai import OpenAI
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam

from motallebzadeh_nir.config import Settings
from motallebzadeh_nir.extraction import RETRYABLE, add_usage
from motallebzadeh_nir.extraction_types import Chunk, ExtractionResult, Status, Triple, Usage
from motallebzadeh_nir.verification_types import (
    EVIDENCE_RULES,
    CallRecord,
    Decision,
    DecisionRecord,
    VerificationResult,
    quote_in_source,
)

PROMPT_VERSION = "verifier-v2"
MAX_BATCH_SIZE = 10

_ANSWER_FORM = (
    '{"decisions": [{"id": "...", "decision": "supported|unsupported|uncertain", '
    '"evidence": "exact quote or null"}]}'
)

SYSTEM_PROMPT = (
    "You check facts extracted from a text. You get the source text and a numbered list of "
    "triples (subject, predicate, object).\n"
    f"{EVIDENCE_RULES}\n"
    f"Reply with only valid JSON of the form {_ANSWER_FORM} "
    "with exactly one entry for every id you were given and no other ids."
)

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


class RejectKind(StrEnum):
    """Why a verifier answer was rejected."""

    INVALID_JSON = "invalid_json"
    INVALID_SCHEMA = "invalid_schema"
    MISSING_IDS = "missing_ids"
    EXTRA_IDS = "extra_ids"
    DUPLICATE_IDS = "duplicate_ids"
    BAD_EVIDENCE = "bad_evidence"


class VerifierParseError(Exception):
    """The model answer cannot be accepted as one decision per requested triple."""

    def __init__(self, kind: RejectKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class ParsedDecision:
    triple_id: str
    decision: Decision
    evidence: str | None


def parse_decisions(raw: str, requested_ids: list[str], source_text: str) -> list[ParsedDecision]:
    """Validate one model answer; raise VerifierParseError if it cannot be accepted."""
    text = raw.strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise VerifierParseError(RejectKind.INVALID_JSON, f"not valid JSON ({exc})") from exc

    items = data.get("decisions") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise VerifierParseError(
            RejectKind.INVALID_SCHEMA, 'expected an object {"decisions": [...]}'
        )

    parsed: list[ParsedDecision] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise VerifierParseError(RejectKind.INVALID_SCHEMA, f"entry {index} is not an object")
        triple_id = item.get("id")
        evidence = item.get("evidence")
        if not isinstance(triple_id, str) or not triple_id:
            raise VerifierParseError(RejectKind.INVALID_SCHEMA, f"entry {index} has no id")
        try:
            raw_decision = item.get("decision")
            if not isinstance(raw_decision, str):
                raise ValueError("decision is not text")
            decision = Decision(raw_decision)
        except ValueError as exc:
            raise VerifierParseError(
                RejectKind.INVALID_SCHEMA, f"entry {index} has an unknown decision"
            ) from exc
        if evidence is not None and not isinstance(evidence, str):
            raise VerifierParseError(RejectKind.INVALID_SCHEMA, f"entry {index}: evidence not text")
        parsed.append(ParsedDecision(triple_id, decision, evidence or None))

    seen: set[str] = set()
    for entry in parsed:
        if entry.triple_id in seen:
            raise VerifierParseError(RejectKind.DUPLICATE_IDS, f"id {entry.triple_id} repeated")
        seen.add(entry.triple_id)
    extra = seen - set(requested_ids)
    if extra:
        raise VerifierParseError(RejectKind.EXTRA_IDS, f"ids not requested: {sorted(extra)}")
    missing = set(requested_ids) - seen
    if missing:
        raise VerifierParseError(RejectKind.MISSING_IDS, f"ids not answered: {sorted(missing)}")

    for entry in parsed:
        if entry.decision is not Decision.SUPPORTED:
            continue
        if not quote_in_source(entry.evidence, source_text):
            raise VerifierParseError(
                RejectKind.BAD_EVIDENCE, f"id {entry.triple_id}: quote is not in the source text"
            )
    return parsed


REPAIR_MESSAGE = (
    "Your previous reply could not be used: {problem}. Reply again with only valid JSON "
    "of the form {form} with exactly one entry for every id you were given."
)


@dataclass(frozen=True)
class VerificationRecord:
    """One verification outcome with everything needed to audit it."""

    result: VerificationResult
    raw_responses: tuple[str, ...]
    failure_kind: str | None


def _batches(triples: list[Triple], size: int = MAX_BATCH_SIZE) -> list[list[Triple]]:
    return [triples[i : i + size] for i in range(0, len(triples), size)]


def _user_message(source_text: str, batch: list[Triple]) -> str:
    listed = "\n".join(f"{t.triple_id}: ({t.subject}; {t.predicate}; {t.object})" for t in batch)
    return f"Source text:\n{source_text}\n\nTriples:\n{listed}"


def _response_usage(response: ChatCompletion) -> Usage:
    raw = response.usage
    if raw is None:
        return Usage()
    return Usage(input_tokens=raw.prompt_tokens, output_tokens=raw.completion_tokens)


def _usage_known(usage: Usage) -> bool:
    return usage.input_tokens is not None and usage.output_tokens is not None


def _call_record(
    chunk: Chunk,
    settings: Settings,
    n_triples: int,
    call_id: str,
    attempt: int,
    usage: Usage,
    latency_s: float,
    outcome: str,
    retried: bool = False,
) -> CallRecord:
    return CallRecord(
        call_id=call_id,
        document_id=chunk.document_id,
        chunk_id=chunk.chunk_id,
        model_id=settings.extractor_model,
        prompt_version=PROMPT_VERSION,
        n_triples=n_triples,
        attempt=attempt,
        is_retry=retried or attempt > 1,
        usage=usage,
        latency_s=latency_s,
        outcome=outcome,
    )


def _failed_record(
    chunk: Chunk,
    settings: Settings,
    n_input: int,
    kind: str,
    message: str,
    calls: list[CallRecord],
    raws: list[str],
    usage: Usage | None,
    usage_complete: bool = True,
    decisions: list[DecisionRecord] | None = None,
) -> VerificationRecord:
    result = VerificationResult(
        document_id=chunk.document_id,
        chunk_id=chunk.chunk_id,
        model_id=settings.extractor_model,
        prompt_version=PROMPT_VERSION,
        status=Status.FAILED,
        n_input=n_input,
        calls=calls,
        decisions=decisions or [],
        partial=bool(decisions),
        error=f"{kind}: {message}",
        usage=usage or Usage(),
        usage_complete=usage_complete,
    )
    return VerificationRecord(result, tuple(raws), kind)


def _decisions(
    chunk: Chunk, triples: list[Triple], answers: dict[str, tuple[ParsedDecision, str]]
) -> list[DecisionRecord]:
    """One record for every candidate answered so far, in candidate order."""
    return [
        DecisionRecord(
            document_id=chunk.document_id,
            chunk_id=chunk.chunk_id,
            triple_id=t.triple_id,
            decision=answers[t.triple_id][0].decision,
            evidence=answers[t.triple_id][0].evidence,
            call_id=answers[t.triple_id][1],
        )
        for t in triples
        if t.triple_id in answers
    ]


def verify_chunk(
    client: OpenAI,
    chunk: Chunk,
    extraction: ExtractionResult,
    settings: Settings,
    max_tokens: int = 4096,
    temperature: float = 0.0,
    max_format_repairs: int = 1,
) -> VerificationRecord:
    """Verify the triples of one chunk in batches of at most MAX_BATCH_SIZE.

    The extraction result is never changed. A rejected answer is retried at most
    max_format_repairs times; if it is still invalid the whole chunk is failed.
    """
    if max_format_repairs < 0:
        raise ValueError("max_format_repairs must be >= 0")
    triples = list(extraction.triples)
    n_input = len(triples)

    if extraction.status is Status.FAILED:
        message = f"the extraction failed ({extraction.error})"
        return _failed_record(chunk, settings, n_input, "extraction_failed", message, [], [], None)
    if (extraction.document_id, extraction.chunk_id) != (chunk.document_id, chunk.chunk_id):
        message = "the extraction result does not belong to this chunk"
        return _failed_record(chunk, settings, n_input, "invalid_input", message, [], [], None)
    ids = [t.triple_id for t in triples]
    if len(ids) != len(set(ids)):
        message = "the input has repeated triple ids"
        return _failed_record(chunk, settings, n_input, "invalid_input", message, [], [], None)

    calls: list[CallRecord] = []
    raws: list[str] = []
    total: Usage | None = None
    complete = True
    answers: dict[str, tuple[ParsedDecision, str]] = {}
    last_attempt = max_format_repairs + 1

    for batch in _batches(triples):
        batch_ids = [t.triple_id for t in batch]
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _user_message(chunk.text, batch)},
        ]
        for attempt in range(1, last_attempt + 1):
            transport_retries = 0
            while True:
                call_id = uuid.uuid4().hex[:12]
                started = time.perf_counter()
                try:
                    response = client.chat.completions.create(
                        model=settings.extractor_model,
                        messages=messages,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        seed=settings.seed,
                    )
                    break
                except openai.OpenAIError as exc:
                    latency = time.perf_counter() - started
                    record = _call_record(
                        chunk,
                        settings,
                        len(batch),
                        call_id,
                        attempt,
                        Usage(),
                        latency,
                        "api_error",
                        retried=transport_retries > 0,
                    )
                    calls.append(record)
                    total = Usage() if total is None else add_usage(total, Usage())
                    complete = False
                    # the same transport retry policy as extract(), which B uses
                    out_of_retries = transport_retries >= settings.llm_max_retries
                    if out_of_retries or not isinstance(exc, RETRYABLE):
                        message = f"{type(exc).__name__}: {exc}"
                        return _failed_record(
                            chunk,
                            settings,
                            n_input,
                            "api_error",
                            message,
                            calls,
                            raws,
                            total,
                            False,
                            decisions=_decisions(chunk, triples, answers),
                        )
                    transport_retries += 1

            latency = time.perf_counter() - started
            used = _response_usage(response)
            total = used if total is None else add_usage(total, used)
            complete = complete and _usage_known(used)

            if not response.choices:
                calls.append(
                    _call_record(
                        chunk,
                        settings,
                        len(batch),
                        call_id,
                        attempt,
                        used,
                        latency,
                        "no_choices",
                        retried=transport_retries > 0,
                    )
                )
                return _failed_record(
                    chunk,
                    settings,
                    n_input,
                    "api_error",
                    "no choices",
                    calls,
                    raws,
                    total,
                    complete,
                    decisions=_decisions(chunk, triples, answers),
                )
            choice = response.choices[0]
            raw = choice.message.content or ""
            raws.append(raw)

            if choice.finish_reason == "length":
                calls.append(
                    _call_record(
                        chunk,
                        settings,
                        len(batch),
                        call_id,
                        attempt,
                        used,
                        latency,
                        "truncated",
                        retried=transport_retries > 0,
                    )
                )
                return _failed_record(
                    chunk,
                    settings,
                    n_input,
                    "truncated",
                    "hit max_tokens",
                    calls,
                    raws,
                    total,
                    complete,
                    decisions=_decisions(chunk, triples, answers),
                )
            try:
                parsed = parse_decisions(raw, batch_ids, chunk.text)
            except VerifierParseError as exc:
                calls.append(
                    _call_record(
                        chunk,
                        settings,
                        len(batch),
                        call_id,
                        attempt,
                        used,
                        latency,
                        exc.kind.value,
                        retried=transport_retries > 0,
                    )
                )
                if attempt == last_attempt:
                    return _failed_record(
                        chunk,
                        settings,
                        n_input,
                        exc.kind.value,
                        str(exc),
                        calls,
                        raws,
                        total,
                        complete,
                        decisions=_decisions(chunk, triples, answers),
                    )
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": REPAIR_MESSAGE.format(problem=exc, form=_ANSWER_FORM),
                    }
                )
                continue

            calls.append(
                _call_record(
                    chunk,
                    settings,
                    len(batch),
                    call_id,
                    attempt,
                    used,
                    latency,
                    "ok",
                    retried=transport_retries > 0,
                )
            )
            for entry in parsed:
                answers[entry.triple_id] = (entry, call_id)
            break

    decisions = _decisions(chunk, triples, answers)
    # a kept triple carries the quote that the verifier checked; A's quote stays in A's log
    verified = [
        t.model_copy(update={"evidence": d.evidence})
        for t, d in zip(triples, decisions, strict=True)
        if d.decision is Decision.SUPPORTED
    ]
    result = VerificationResult(
        document_id=chunk.document_id,
        chunk_id=chunk.chunk_id,
        model_id=settings.extractor_model,
        prompt_version=PROMPT_VERSION,
        status=Status.OK,
        n_input=n_input,
        verified_triples=verified,
        decisions=decisions,
        calls=calls,
        usage=total or Usage(input_tokens=0, output_tokens=0),
        usage_complete=complete,
    )
    return VerificationRecord(result, tuple(raws), None)
