import runpy
from pathlib import Path

ROWS = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "budget_ledger.py"))["rows"]()


def total(category: str) -> int:
    return sum(r["total_tokens"] or 0 for r in ROWS if r["category"] == category)


def test_parts_are_separate_and_add_up_to_the_cap() -> None:
    assert total("known_past") == 157_624
    assert total("forecast") == 2_159_830
    assert total("forecast") + total("reserve") == 2_591_796
    assert total("headroom") == 250_580
    assert all(r["total_tokens"] == "" for r in ROWS if r["category"] == "unknown_past")
