import json
import runpy
from pathlib import Path

ROOT = Path(__file__).parents[1]
map_triple = runpy.run_path(str(ROOT / "scripts" / "dev" / "relation_map.py"))["map_triple"]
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


def test_type_check_blocks_a_wrong_object() -> None:
    triple = {"subject": "s", "predicate": "has runway length", "object": "Thurleigh"}
    ranges = {"runwayLength": "number"}
    result = map_triple(triple, "ont_3_airport", ["runwayLength"], RULES, ranges)
    assert result["predicate"] == "has runway length"
    triple["object"] = "1095"
    result = map_triple(triple, "ont_3_airport", ["runwayLength"], RULES, ranges)
    assert result["predicate"] == "runwayLength"
