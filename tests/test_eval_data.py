import hashlib
import json
from pathlib import Path

import pytest

from motallebzadeh_nir.eval_data import load


def fixture(tmp_path: Path, ids: list[str]) -> tuple[Path, Path]:
    data = tmp_path / "data/dbpedia_webnlg"
    (data / "ground_truth").mkdir(parents=True)
    (data / "ontologies").mkdir()
    name = "data/dbpedia_webnlg/ground_truth/ont_1_x_ground_truth.jsonl"
    rows = [{"id": i, "sent": f"Text {i}.", "triples": [{"sub": "a"}]} for i in ("t1", "t2")]
    (tmp_path / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
    (data / "ontologies/1_x_ontology.json").write_text('{"relations": [{"pid": "r"}]}')
    manifest = {
        "counts": {"eval": len(ids)},
        "items": [{"split": "eval", "ontology": "ont_1_x", "id": i, "group_id": "g"} for i in ids],
        "file_sha256": {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path / "manifest.json", tmp_path / name


def test_only_manifest_sentences_are_loaded_without_gold(tmp_path: Path) -> None:
    manifest, _ = fixture(tmp_path, ["t2"])
    data = load(manifest, tmp_path)
    assert data.texts == {"t2": {"id": "t2", "text": "Text t2.", "ontology": "ont_1_x"}}
    assert data.predicates == {"ont_1_x": ["r"]}
    assert data.references[0]["triples"] == [{"sub": "a"}]


@pytest.mark.parametrize("ids", [["t1", "t1"], ["t1", "t3"]])
def test_duplicate_or_missing_ids_are_rejected(tmp_path: Path, ids: list[str]) -> None:
    manifest, _ = fixture(tmp_path, ids)
    with pytest.raises(ValueError):
        load(manifest, tmp_path)


def test_changed_file_is_rejected(tmp_path: Path) -> None:
    manifest, source = fixture(tmp_path, ["t1"])
    source.write_text(source.read_text() + "\n")
    with pytest.raises(ValueError, match="differs"):
        load(manifest, tmp_path)
