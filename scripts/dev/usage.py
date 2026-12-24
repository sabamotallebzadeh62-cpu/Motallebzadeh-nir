from typing import Any


def known_usage(row: dict[str, Any]) -> tuple[int, int, int]:
    """Return known input tokens, known output tokens and unknown attempts."""
    log = row.get("attempt_log") or [c["usage"] for c in row.get("calls") or []]
    if not log:
        if row.get("attempts") == 0:
            return 0, 0, 0
        log = [row.get("usage") or {}]
    tin = sum(x.get("input_tokens") or 0 for x in log)
    tout = sum(x.get("output_tokens") or 0 for x in log)
    unknown = sum(x.get("input_tokens") is None or x.get("output_tokens") is None for x in log)
    return tin, tout, unknown
