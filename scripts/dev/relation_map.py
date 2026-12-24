"""Deterministic relation-name mapping (#43). It never reads gold triples."""

import re
from typing import Any


def norm(name: str) -> str:
    return re.sub(r"[_\s]+", "", name).lower()


def map_triple(
    triple: dict[str, str], ontology: str, pids: list[str], rules: list[dict[str, Any]]
) -> dict[str, str]:
    """Return the triple with a schema PID, or unchanged if there is no clear rule."""
    source = triple["predicate"]
    if source in pids:
        return dict(triple)
    for pid in pids:
        if norm(source) in (norm(pid), "has" + norm(pid)):
            return triple | {"predicate": pid}
    for rule in rules:
        same = rule["ontology"] == ontology and norm(rule["source"]) == norm(source)
        if same and rule["status"] == "mapped" and rule["pid"] in pids:
            new = triple | {"predicate": rule["pid"]}
            if rule["direction"] == "inverse":
                new |= {"subject": triple["object"], "object": triple["subject"]}
            return new
    return dict(triple)
