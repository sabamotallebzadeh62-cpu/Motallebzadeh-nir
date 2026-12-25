"""Deterministic relation-name mapping (#43). It never reads gold triples."""

import re
from typing import Any


def norm(name: str) -> str:
    return re.sub(r"[_\s]+", "", name).lower()


LITERAL_RANGES = ("number", "Date", "Year")


def type_ok(value: str, value_range: str) -> bool:
    """A surface check only: predictions carry no entity types."""
    if value_range in LITERAL_RANGES:
        return any(ch.isdigit() for ch in value)
    if value_range in ("", "string"):
        return True
    return not re.fullmatch(r"[\d.,\s-]+", value)


def map_triple(
    triple: dict[str, str],
    ontology: str,
    pids: list[str],
    rules: list[dict[str, Any]],
    ranges: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return the triple with a schema PID, or unchanged if there is no clear rule."""
    source = triple["predicate"]
    if source in pids:
        return dict(triple)
    for pid in pids:
        if norm(source) in (norm(pid), "has" + norm(pid)):
            new = triple | {"predicate": pid}
            if type_ok(new["object"], (ranges or {}).get(pid, "")):
                return new
            return dict(triple)
    for rule in rules:
        same = rule["ontology"] == ontology and norm(rule["source"]) == norm(source)
        if same and rule["status"] == "mapped" and rule["pid"] in pids:
            new = triple | {"predicate": rule["pid"]}
            if rule["direction"] == "inverse":
                new |= {"subject": triple["object"], "object": triple["subject"]}
            if type_ok(new["object"], (ranges or {}).get(rule["pid"], "")):
                return new
    return dict(triple)
