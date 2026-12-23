import runpy
from pathlib import Path

PATH = Path(__file__).parents[1] / "scripts" / "dev" / "usage.py"
known_usage = runpy.run_path(str(PATH))["known_usage"]


def test_failed_attempt_then_success() -> None:
    log = [
        {"input_tokens": None, "output_tokens": None},
        {"input_tokens": 467, "output_tokens": 491},
    ]
    assert known_usage({"attempt_log": log}) == (467, 491, 1)


def test_no_call_costs_zero() -> None:
    assert known_usage({"attempts": 0, "attempt_log": []}) == (0, 0, 0)
