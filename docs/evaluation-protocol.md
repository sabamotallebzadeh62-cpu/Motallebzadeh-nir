# Held-out evaluation protocol (#18)

Status: **HOLD**, proposed on 2026-12-26. It needs a dated decision by the supervisor and curator.
A hold blocks every evaluation call. Items marked (proposed) are not agreed yet.

## Question and data
Does a second verification step (C) justify its token cost compared with a one-call control (B)?

- Text2KGBench DBpedia-WebNLG, commit 50a3d255. IDs and groups: `configs/data-manifest.json`.
- Evaluation: 100 test sentences, 20 per ontology, 40 approximate source groups.
- Development: 30 train sentences (5 for KGGen). Never pooled with evaluation.
- Ontology choice: approval not recorded as merged (PR #39).
- Out of scope: MINE, the judge, standalone WebNLG, 8B and model-size comparisons.

## Methods
| Method | Steps | Ontology relation list | Outcomes |
|---|---|---|---|
| A | one extraction call | yes | 100 x 3 |
| B | extraction and evidence rules in one call | yes | 100 x 3 |
| C | verifies the saved A triples of the same repeat, batches of at most 10 | no | 100 x 3 |
| D | KGGen 0.4.0 with clustering | no | 100 x 1, matched to repeat 1 |

B versus C compares complete workflows, not graph structure alone.

## Settings
- One checkpoint for all methods: `iairlab/qwen3.8-27b` (proposed; needs approval).
- Output limit 4,096 tokens per request. The dev A run used its own config; evaluation uses 4,096.
- Temperature 0.2; seeds 17, 29, 43 per repeat; 17 for D (proposed). Development used
  temperature 0. If the gateway ignores seeds, report matched repeat IDs only.
- One format repair; at most two transport retries per request.
- B and C: `verifier-v2` rules (a34fe76). Prompt hashes: verifier 15965a687f74ac3f,
  A 0511e15c1b825deb, B 48531747adc577de (before the relation list is added).
- Mapping: relation map v1.2 (5e7690f), SHA-256 cf78c52e082ff611.... Frozen before test output.
- Scorer: unmodified `run_eval.py` at 50a3d255.

## Outcomes and analysis
- Primary: official `avg_f1` on raw relation names, averaged over the three repeats.
- Sensitivity: mapped names; unfiltered strict P/R/F1.
- Failed or truncated output: stays in the denominator as no prediction, counted separately.
- Valid empty graph: scored as an empty prediction, counted as valid.
- Missing ID or repeat: the run is incomplete and no comparison is reported.
- Hypothesis (proposed): F1(C) - F1(B) is at least +2 points.
- Interval (proposed): paired bootstrap of source groups within ontology, 10,000 resamples,
  seed 42, 95% percentile. It uses unrounded sentence scores from the official filtered triples.
- Decision (proposed): C is worthwhile if the difference is at least +2 points and the lower
  bound is above 0; not worthwhile if the upper bound is below +2; otherwise inconclusive.
  Token cost is reported next to it. With 40 groups the interval may be wide.

## Budget (tokens)
| Part | Known or forecast |
|---|---|
| Past: A, B and C development, A counted once | 99,265 |
| Past: KGGen, five sentences | 58,359 |
| Past: November probes | 371 |
| Forecast A / B / verification (300 each) | 245,090 / 436,090 / 311,470 |
| Forecast D (100) | 1,167,180 |
| Forecast total | 2,159,830 |
| With 20% reserve | 2,591,796 |
| Headroom under 3,000,000 | 250,209 |

Unknown and not included: one failed B attempt, the first smoke test, gateway totals.
Details: `results/budget-ledger.csv`.
**Risk:** if every KGGen sentence cost as much as the largest of the five (15,550), evaluation
plus 20% reserve plus past spend would be about 3,215,175 tokens, above the cap by about 215,175.
The D forecast rests on five sentences. The 3,000,000 cap stays in force (#18, 28 December).

Limits (proposed): 4,000 requests and 24 hours per run for A-C, in `configs/eval-protocol.yaml`.
Before each A-C request the runner reserves a worst case (input bytes, chat overhead and the
full output limit) and refuses it if the project cap or a stage ceiling could be passed. A request
with unknown usage keeps its reservation. Nothing is sent while past use or the remaining quota
is unknown, or through a client that retries by itself. An interrupted row stops the run until
an operator reconciles it; the time limit counts from the first request. KGGen is not under this
guard yet, including DSPy fallbacks.

## Stop rule
Stop before the next request when a limit is reached, when settings or the fingerprint differ,
or when a ledger is inconsistent. No sample reduction or model substitution without a new decision.

## Open before "go"
1. Approval of checkpoint, temperature, seeds, threshold, interval and limits.
2. #41, #14 and #43 reviewed; #45 reviewed; KGGen brought under the spending guard.
3. KGGen output-limit pilot: D keeps 4,096 unless a new limit is agreed.
4. #46: run D, load the real evaluation inputs, score each repeat.
5. Ontology approval (PR #39).

## Decision
| Date | Decision | Supervisor | Curator |
|---|---|---|---|
| | | | |
