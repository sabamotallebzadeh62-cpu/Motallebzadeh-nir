# KGGen coverage (#48)

`kggen_coverage.py` writes `kggen-coverage.csv` (one row per held-out ID, matched with
repeat 1 of A, B and C) and `kggen-graphs.jsonl` (before clustering, after clustering, and
mapped names) from the local run log.

- KGGen ran once per sentence, so nothing here measures its run-to-run stability.
- Cost is per sentence. The request log does not record the KGGen stage, so a split between
  extraction and clustering cost is not available.
- The mapped graphs apply `configs/relation-map-v1.json` to the clustered graph only.
