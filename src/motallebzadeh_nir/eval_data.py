"""Load the frozen held-out sentences named in the data manifest. Makes no model call.

Method inputs hold only id, text and ontology. Reference triples are returned apart, for the
scorer alone.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple


class EvalData(NamedTuple):
    texts: dict[str, dict[str, str]]
    predicates: dict[str, list[str]]
    groups: dict[str, str]
    references: list[dict[str, Any]]


def load(manifest_path: Path, repo: Path, split: str = "eval") -> EvalData:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = [i for i in manifest["items"] if i["split"] == split]
    wanted = {i["id"]: i["ontology"] for i in items}
    if len(wanted) != len(items) or len(items) != manifest["counts"][split]:
        raise ValueError("manifest has duplicate IDs or the wrong count")
    texts: dict[str, dict[str, str]] = {}
    predicates: dict[str, list[str]] = {}
    references: list[dict[str, Any]] = []
    for ontology in sorted(set(wanted.values())):
        # Development sentences come from the upstream train split (used by the pilot).
        folder, suffix = ("train", "train") if split == "dev" else ("ground_truth", "ground_truth")
        name = f"data/dbpedia_webnlg/{folder}/{ontology}_{suffix}.jsonl"
        raw = (repo / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["file_sha256"][name]:
            raise ValueError(f"file differs from the manifest: {name}")
        for line in raw.decode("utf-8").splitlines():
            row = json.loads(line)
            key = row["id"]
            if wanted.get(key) != ontology:
                continue
            if key in texts:
                raise ValueError(f"duplicate sentence: {key}")
            texts[key] = {"id": key, "text": row["sent"], "ontology": ontology}
            references.append(
                {"id": key, "ontology": ontology, "sent": row["sent"], "triples": row["triples"]}
            )
        schema = repo / f"data/dbpedia_webnlg/ontologies/{ontology[4:]}_ontology.json"
        relations = json.loads(schema.read_text(encoding="utf-8"))["relations"]
        predicates[ontology] = [r["pid"] for r in relations]
    if set(texts) != set(wanted):
        raise ValueError(f"sentences missing from the files: {len(set(wanted) - set(texts))}")
    groups = {i["id"]: i["group_id"] for i in items}
    return EvalData(texts, predicates, groups, references)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the held-out inputs. Prints no text.")
    parser.add_argument("--manifest", type=Path, default=Path("configs/data-manifest.json"))
    parser.add_argument("--repo", type=Path, default=Path("data/raw/Text2KGBench"))
    args = parser.parse_args()
    data = load(args.manifest, args.repo)
    for ontology, count in sorted(Counter(r["ontology"] for r in data.references).items()):
        print(ontology, count, "sentences,", len(data.predicates[ontology]), "relations")
    print("sentences:", len(data.texts), "source groups:", len(set(data.groups.values())))
    blob = json.dumps([data.texts, data.predicates], sort_keys=True).encode()
    print("input fingerprint:", hashlib.sha256(blob).hexdigest()[:16])


if __name__ == "__main__":
    main()
