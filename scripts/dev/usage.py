from typing import Any


def attempts(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Usage of every attempted call: calls[] for the verifier, attempt_log for A and B."""
    if "calls" in row:
        return [call.get("usage") or {} for call in row["calls"]]
    if row.get("attempt_log"):
        return list(row["attempt_log"])
    if row.get("attempts") == 0:
        return []
    return [row.get("usage") or {}]


def known_usage(row: dict[str, Any]) -> tuple[int, int, int]:
    """Return known input tokens, known output tokens and calls with incomplete usage."""
    log = attempts(row)
    tin = sum(x.get("input_tokens") or 0 for x in log)
    tout = sum(x.get("output_tokens") or 0 for x in log)
    unknown = sum(x.get("input_tokens") is None or x.get("output_tokens") is None for x in log)
    return tin, tout, unknown
