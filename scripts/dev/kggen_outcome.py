"""Sentence outcome of a KGGen record. No project imports: kggen_check runs without them."""

from typing import Any

OUTCOMES = ("ok", "valid_empty", "recovered", "truncated", "failed")
USABLE = ("ok", "valid_empty", "recovered")


def outcome(record: dict[str, Any]) -> str:
    """ok, valid_empty, recovered, truncated or failed.

    A final graph is kept when KGGen returned one and the last call was not cut off.
    "recovered" means an earlier call was cut off and KGGen still finished; it does not
    prove that nothing was lost in that call.
    """
    finish = [call.get("finish_reason") for call in record.get("calls") or []]
    cut = "length" in finish
    if record["status"] != "ok":
        return "truncated" if cut else "failed"
    if finish and finish[-1] == "length":
        return "truncated"
    if cut:
        return "recovered"
    return "ok" if record["triples"] else "valid_empty"


def usable(result: str) -> bool:
    return result in USABLE


def owned(triples: list[Any], document_id: Any) -> bool:
    """Every triple is a record of this document, so lists swapped between rows are rejected."""
    return all(isinstance(t, dict) and t.get("document_id") == document_id for t in triples)


def predictions(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Scored triples of one saved graph row. An inconsistent row is rejected."""
    result, graph = row.get("outcome"), row.get("clustered")
    if result not in OUTCOMES:
        raise ValueError(f"unknown KGGen outcome: {row.get('id')} {result}")
    keep = usable(result)
    consistent = row.get("status") == ("ok" if keep else "failed")
    consistent &= isinstance(graph, list) if keep else graph is None
    if result == "ok":
        consistent &= bool(graph)
    if result == "valid_empty":
        consistent &= graph == []
    consistent &= owned(row.get("raw") or [], row.get("id")) and owned(graph or [], row.get("id"))
    if not consistent:
        raise ValueError(f"inconsistent KGGen record: {row.get('id')} {result}")
    return graph if isinstance(graph, list) else []


def outcome_counts(results: list[str]) -> dict[str, int]:
    return {name: results.count(name) for name in OUTCOMES}


def extraction_predictions(row: dict[str, Any], field: str) -> list[dict[str, Any]]:
    """Scored triples of an A, B or C row. A failed row must not carry predictions."""
    status, triples = row.get("status"), row.get(field)
    consistent = status in ("ok", "failed")
    if status == "ok":  # a missing, null or {} graph is not a valid empty one
        consistent &= isinstance(triples, list) and owned(triples, row.get("document_id"))
    else:
        consistent &= not triples
    if not consistent:
        raise ValueError(f"inconsistent record: {row.get('document_id')} {status}")
    return triples or []


def unknown_usage(calls: list[dict[str, Any]]) -> tuple[int, int]:
    """Number of calls with a missing input value and with a missing output value."""
    missing_in = sum(c.get("input_tokens") is None for c in calls)
    missing_out = sum(c.get("output_tokens") is None for c in calls)
    return missing_in, missing_out
