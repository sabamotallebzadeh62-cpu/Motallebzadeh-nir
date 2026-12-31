"""Deterministic relation-name mapping (#43). It never reads gold triples."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any


def norm(name: str) -> str:
    return re.sub(r"[_\s]+", "", name).lower()


FORMATS = {
    "number": r"[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?([eE][+-]?\d+)?",
    "Year": r"\d{4}",
    "Date": r"\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{1,2}, \d{4}",
}


def type_ok(value: str, value_range: str) -> bool:
    """Value format only: predictions carry no entity types."""
    if value_range in FORMATS:
        return re.fullmatch(FORMATS[value_range], value.strip()) is not None
    if value_range in ("", "string"):
        return True
    return not re.fullmatch(r"[\d.,\s-]+", value)


def strict_key(subject: str, relation: str, obj: str) -> tuple[str, str, str]:
    """Three separate fields, so text cannot move from one field into another."""
    return norm(subject), norm(relation), norm(obj)


def explain(
    triple: dict[str, str],
    ontology: str,
    pids: list[str],
    rules: list[dict[str, Any]],
    ranges: dict[str, str] | None = None,
) -> tuple[dict[str, str], str]:
    """Return the (possibly renamed) triple and the status of the rule that was used."""
    source = triple["predicate"]
    if source in pids:
        return dict(triple), "exact_pid"
    new, status = None, "no_rule"
    for pid in pids:
        if norm(source) == norm(pid):
            new, status = triple | {"predicate": pid}, "pid_name"
            break
    if new is None:
        for rule in rules:
            if rule["ontology"] != ontology or norm(rule["source"]) != norm(source):
                continue
            if rule["status"] != "mapped" or rule["pid"] not in pids:
                return dict(triple), rule["status"]
            new, status = triple | {"predicate": rule["pid"]}, "alias"
            if rule["direction"] == "inverse":
                new |= {"subject": triple["object"], "object": triple["subject"]}
            break
    if new is None:
        return dict(triple), status
    if not type_ok(new["object"], (ranges or {}).get(new["predicate"], "")):
        return dict(triple), "value_format"
    return new, status


def map_triple(
    triple: dict[str, str],
    ontology: str,
    pids: list[str],
    rules: list[dict[str, Any]],
    ranges: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return the triple with a schema PID, or unchanged if there is no clear rule."""
    return explain(triple, ontology, pids, rules, ranges)[0]


def index_exact(rows: list[dict[str, Any]], field: str, expected: set[str]) -> dict[str, Any]:
    """Index rows by ID; reject duplicates and missing IDs. Other IDs are ignored."""
    out: dict[str, Any] = {}
    for row in rows:
        if row[field] not in expected:
            continue
        if row[field] in out:
            raise ValueError(f"duplicate ID: {row[field]}")
        out[row[field]] = row
    if set(out) != expected:
        raise ValueError(f"missing IDs: {sorted(expected - set(out))}")
    return out


# The frozen map (v1.2). Every consumer loads it through this check.
MAP_SHA256 = "cf78c52e082ff611c9837813512177a860b392ef5bd6971fcfadcc81e3cf77a8"


def load_rules(path: Path) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MAP_SHA256:
        raise ValueError(f"relation map differs from the frozen one: {path}")
    return json.loads(raw)["rules"]
