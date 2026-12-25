import runpy
from pathlib import Path

import pytest

PATH = Path(__file__).parents[1] / "scripts" / "dev" / "resume.py"
finished = runpy.run_path(str(PATH))["finished"]

ROW = {"document_id": "d", "prompt_version": "v2", "a_run_id": "run"}


def test_matching_row_is_skipped() -> None:
    assert finished([ROW], {"d": "run"}, "v2") == {"d"}


@pytest.mark.parametrize(
    "rows",
    [[ROW | {"prompt_version": "v1"}], [ROW | {"a_run_id": "other"}], [ROW, ROW]],
)
def test_other_version_parent_or_duplicate_is_rejected(rows: list[dict[str, str]]) -> None:
    with pytest.raises(ValueError, match="d:"):
        finished(rows, {"d": "run"}, "v2")
