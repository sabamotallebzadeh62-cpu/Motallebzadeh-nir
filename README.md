# Does a separate verification call help triple extraction?

[Русская версия](README.ru.md)

Semester research project (NIR), Saba Motallebzadeh, ITMO University. Supervisor: A. S. Voskresenskii.

The question: on the same sentences and checkpoint, how do one-call extraction with evidence rules
(B) and extraction followed by batched verification (C) compare in F1 and token cost? A is plain
extraction, D is KGGen 0.4.0 as an external reference. Data: 100 held-out sentences of
Text2KGBench DBpedia-WebNLG, three repeats of A, B and C, one run of D.

## Result

| Method | Official F1, % (A-C: mean of 3 repeats) |
|---|---|
| A extract | 39.3 |
| B one call | 36.4 |
| C extract, then verify | 39.1 |
| D KGGen, original relation names | 0.3 |

C - B is 2.7 points (95% interval 0.3 to 5.2); a gain of at least 2 points is not shown. C does not
improve on A. There is no cost verdict: two B requests returned no usage.

Protocol: [docs/evaluation-protocol.md](docs/evaluation-protocol.md). Paper source: [paper/](paper/).

## Setup

Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
make check
```

## Data

```bash
git clone https://github.com/cenguix/Text2KGBench data/raw/Text2KGBench
git -C data/raw/Text2KGBench checkout 50a3d255
uv run python -m motallebzadeh_nir.eval_data   # checks file hashes against the manifest
```

Sentence IDs, source groups and file hashes: `configs/data-manifest.json`.

## Rebuild tables and figures (no model calls)

```bash
uv run --with matplotlib --with nltk python scripts/rebuild.py
```

It reads `results/eval-live/full/` and writes `results/eval/rebuild/`. It stops if the official or
strict scores, or C - B, differ from `report.md`. The first run downloads NLTK tokenizer data.

## Live run (spends tokens)

Fill in `LLM_BASE_URL` and `LLM_API_KEY` in `.env` (copy `.env.example`). Commit changes in `src`,
`scripts` and `configs` first. The runner refuses to send during the hours closed in
`configs/eval-protocol.yaml`.

```bash
REQ=scripts/dev/requirements-kggen.txt
uv run --with-requirements $REQ --with nltk python scripts/run_eval.py pilot
uv run --with-requirements $REQ --with nltk python scripts/run_eval.py full
```

Seeds 17, 29, 43 (D: 17), temperature 0.2, at most 4,096 output tokens. We did not verify that the
server honours seeds, so a new run need not give the same predictions. The saved outputs do
rebuild the same numbers.

## AI assistance

An AI assistant (Claude) helped write code, analyse results and draft text, including the accepted
judgments in `results/eval/error-audit.csv`. The author is responsible for the content.

## Licence

[MIT](LICENSE), from the lab template.
