import json
from pathlib import Path

from dotenv import load_dotenv
from resume import finished

from motallebzadeh_nir.config import load_settings
from motallebzadeh_nir.extraction import build_client
from motallebzadeh_nir.extraction_types import Chunk, ExtractionResult
from motallebzadeh_nir.verification import PROMPT_VERSION, verify_chunk

A_RUNS = [
    "778adec5d46b4c5fb8afee0745a0d956",
    "6201b607101a465eba52e7719f93ac70",
    "7be12f7e29404af9934962fa12c3270e",
    "84a6c5c184a44b13b7b03ad5416490b8",
    "f585ce5b949c4942bb33a57cbec17b91",
]

load_dotenv()
settings = load_settings()
client = build_client(settings)
with open("data/prepared/text2kgbench/dev_inputs.jsonl") as fh:
    texts = {r["id"]: r["text"] for r in map(json.loads, fh)}
# one file per prompt version, so a v1 result never counts as a v2 result
out = Path(f"data/dev_run/C_{PROMPT_VERSION}.jsonl")
logs = {}
for run in A_RUNS:
    for line in Path(f"data/logs/{run}/extraction_raw.jsonl").read_text().splitlines():
        row = json.loads(line)
        assert row["document_id"] not in logs, f"duplicate A record: {row['document_id']}"
        logs[row["document_id"]] = (run, row)
saved = out.read_text().splitlines() if out.exists() else []
parents = {i: run for i, (run, _) in logs.items()}
done = finished([json.loads(line) for line in saved], parents, PROMPT_VERSION)

with out.open("a") as fh:
    for i, (run, row) in logs.items():
        if i in done:
            continue
        a = ExtractionResult.model_validate(
            {k: v for k, v in row.items() if k in ExtractionResult.model_fields}
        )
        chunk = Chunk(document_id=i, chunk_id=row["chunk_id"], text=texts[i])
        rec = verify_chunk(client, chunk, a, settings, max_tokens=4096)
        data = rec.result.model_dump(mode="json")
        data["raw_responses"] = list(rec.raw_responses)
        data["a_run_id"] = run
        fh.write(json.dumps(data) + "\n")
        fh.flush()
        print(i, data["status"], len(a.triples), "->", len(data["verified_triples"]))
