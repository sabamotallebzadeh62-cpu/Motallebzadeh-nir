"""Sentence outcome of a KGGen record. No project imports: kggen_check runs without them."""

from typing import Any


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
    return result in ("ok", "valid_empty", "recovered")


def unknown_usage(calls: list[dict[str, Any]]) -> tuple[int, int]:
    """Number of calls with a missing input value and with a missing output value."""
    missing_in = sum(c.get("input_tokens") is None for c in calls)
    missing_out = sum(c.get("output_tokens") is None for c in calls)
    return missing_in, missing_out
