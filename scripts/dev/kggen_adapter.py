"""Turn saved KGGen records into the common triple format and label call stages (#14)."""

from typing import Any


def adapt(triples: list[list[str]]) -> list[dict[str, str]]:
    """Keep direction and relation text as they are; only sort, so the output is deterministic."""
    out = []
    for item in sorted(triples):
        if len(item) != 3:
            raise ValueError(f"not a triple: {item}")
        out.append(dict(zip(("subject", "predicate", "object"), item, strict=True)))
    return out


def outcome(record: dict[str, Any]) -> str:
    """ok, empty (a valid empty graph), truncated or failed. Only ok and empty are usable."""
    if any(call.get("finish_reason") == "length" for call in record.get("calls") or []):
        return "truncated"
    if record["status"] != "ok":
        return "failed"
    return "ok" if record["triples"] else "empty"


def graphs(record: dict[str, Any]) -> dict[str, Any]:
    """Graphs before and after clustering. An unusable sentence has no clustered graph."""
    result = outcome(record)
    usable = result in ("ok", "empty")
    return {
        "id": record["id"],
        "status": record["status"] if usable else "failed",
        "outcome": result,
        "raw": adapt(record["raw_triples"]),
        "clustered": adapt(record["triples"]) if usable else None,
    }


def stage(call: dict[str, Any]) -> str:
    """The first line of the task objective in the system prompt."""
    system = call["messages"][0]["content"]
    _, found, rest = system.partition("your objective is:")
    lines = [line.strip() for line in rest.splitlines() if line.strip()]
    return lines[0][:90] if found and lines else "unknown"
