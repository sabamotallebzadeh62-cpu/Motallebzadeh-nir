import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
MODULE = runpy.run_path(str(ROOT / "scripts" / "dev" / "relation_map.py"))
map_triple, explain = MODULE["map_triple"], MODULE["explain"]
strict_key, type_ok, index_exact = MODULE["strict_key"], MODULE["type_ok"], MODULE["index_exact"]
RULES = json.loads((ROOT / "configs" / "relation-map-v1.json").read_text())["rules"]


def run(predicate: str, ontology: str, pids: list[str]) -> dict[str, str]:
    triple = {"subject": "s", "predicate": predicate, "object": "o"}
    result: dict[str, str] = map_triple(triple, ontology, pids, RULES)
    return result


def test_unambiguous_location() -> None:
    assert run("is located in", "ont_3_airport", ["location"])["predicate"] == "location"


def test_ambiguous_city_or_country_is_kept() -> None:
    assert run("is in", "ont_3_airport", ["city", "country"])["predicate"] == "is in"


def test_schema_without_location() -> None:
    assert run("is located in", "ont_5_athlete", ["club"])["predicate"] == "is located in"


def test_inverse_rule_swaps_direction() -> None:
    result = run("is operating organisation for", "ont_3_airport", ["operatingOrganisation"])
    assert (result["subject"], result["object"]) == ("o", "s")


def test_name_variants_of_a_pid() -> None:
    assert run("is part of", "ont_4_building", ["isPartOf"])["predicate"] == "isPartOf"
    assert run("has club", "ont_5_athlete", ["club"])["predicate"] == "club"


def test_has_prefix_is_not_a_blanket_rule() -> None:
    assert run("has discovered", "ont_8_celestialbody", ["discovered"])["predicate"] == (
        "has discovered"
    )


def test_non_equivalent_predicate_is_kept() -> None:
    assert run("plays for", "ont_5_athlete", ["club"])["predicate"] == "plays for"


def test_shifted_field_boundary_does_not_match() -> None:
    assert strict_key("Bedford", "Aerodrome location", "Thurleigh") != strict_key(
        "Bedford Aerodrome", "location", "Thurleigh"
    )


@pytest.mark.parametrize(
    "other", [("x", "location", "b"), ("a", "location", "x"), ("b", "location", "a")]
)
def test_wrong_entity_or_reversed_roles_do_not_match(other: tuple[str, str, str]) -> None:
    assert strict_key(*other) != strict_key("a", "location", "b")


def test_malformed_triple_is_rejected() -> None:
    with pytest.raises(KeyError):
        map_triple({"subject": "s", "object": "o"}, "ont_3_airport", ["location"], RULES)


@pytest.mark.parametrize(
    ("value", "kind", "ok"),
    [
        ("1095", "number", True),
        ("352497000000.0", "number", True),
        ("Terminal 2", "number", False),
        ("2015-06-27", "number", False),
        ("2015-06-27", "Date", True),
        ("built in 1999", "Year", False),
    ],
)
def test_value_format(value: str, kind: str, ok: bool) -> None:
    assert type_ok(value, kind) is ok


def test_rejected_format_is_flagged() -> None:
    triple = {"subject": "s", "predicate": "runway length", "object": "Terminal 2"}
    ranges = {"runwayLength": "number"}
    result, status = explain(triple, "ont_3_airport", ["runwayLength"], RULES, ranges)
    assert (result, status) == (triple, "value_format")


@pytest.mark.parametrize("rows", [[{"id": "a"}, {"id": "a"}], []])
def test_duplicate_or_missing_ids_are_rejected(rows: list[dict[str, str]]) -> None:
    with pytest.raises(ValueError, match="ID"):
        index_exact(rows, "id", {"a"})
