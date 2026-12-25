# Corrected development results (#40)

Regenerate offline (needs the local data/ logs):
`scripts/dev/official.py`, then `scripts/dev/export_v1.py`.

- `rows.csv`: 90 rows (30 sentences x A, B, C). `table.csv`: aggregates.
- The original CSV (`results/dev_table_2026-12-22.csv`) is unchanged. Its B token average (1422)
  left out a whole sentence; the corrected known average is 1453.6.
- One B attempt failed with a connection error; its usage stays unknown.
  Gateway records were not checked.
- Known project spend for these rows, with A counted once: 99,265 tokens.
  KGGen and the initial one-sentence smoke test are not included.
- P, R and F1 are computed without intermediate rounding from the official
  evaluator's filtered triples, and checked against its two-decimal scores.
- `group_id` comes from `configs/data-manifest.json` at a0321e6 and is an approximation.

## After review (25 December)

- Results are preliminary (v1 prompts, 30 development sentences).
- Verifier usage is counted per call from `calls[]`; incomplete calls are reported separately.
- The export rejects duplicate IDs and a C row whose parent is not the A run of that sentence.
- `removals_check.py` reruns the export and writes `removals-audit.md`.
- Elapsed time was not recorded per A/B attempt in v1.
