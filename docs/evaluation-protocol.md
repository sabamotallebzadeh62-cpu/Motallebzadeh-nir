# Held-out evaluation protocol (#18)

Status: **GO** (29 December 2026), see the last section. Earlier HOLD and budget text below is kept as history.
A hold blocks every model call, including probes, the KGGen pilot and retries. The settings below
are the ones put forward for sign-off; none is final without the dated decision.

## Question and data
On the same Text2KGBench sentences and checkpoint, how do one-call extraction with evidence rules
(B) and extraction followed by batched verification (C) compare in official avg_f1 and in total
tokens per sentence?

- Text2KGBench DBpedia-WebNLG, commit 50a3d255. IDs and groups: `configs/data-manifest.json`.
- Evaluation: 100 test sentences, 20 per ontology, 40 approximate source groups.
- Development: 30 train sentences (5 for KGGen). Never pooled with evaluation.
- The five ontologies were approved (review on PR #38). The manifest and generator carry that
  note, as in PR #39.
- Out of scope: MINE, the judge, standalone WebNLG, 8B and model-size comparisons.

## Methods
| Method | Steps | Ontology relation list | Outcomes |
|---|---|---|---|
| A | one extraction call | yes | 100 x 3 |
| B | extraction and evidence rules in one call | yes | 100 x 3 |
| C | verifies the saved A triples of the same repeat, batches of at most 10 | no | 100 x 3 |
| D | KGGen 0.4.0 with clustering | no | 100 x 1, matched to repeat 1 |

B generates its own candidates; C only filters the saved A triples. The comparison is between
complete workflows: it does not isolate the effect of a second call or of graph structure.
C versus A measures the filter on fixed candidates.

## Settings
- One checkpoint for all methods: `iairlab/qwen3.8-27b` (needs sign-off).
- Output limit 4,096 tokens per request. The dev A run used its own config; evaluation uses 4,096.
- Temperature 0.2; seeds 17, 29, 43 per repeat; 17 for D. Development used
  temperature 0. If seeds are unsupported, use matched repeat IDs and disclose it.
- One format repair; at most two transport retries per request, where applicable.
- Log the effective settings, the code revision and whether a method saw the relation list.
- B and C: `verifier-v2` rules (a34fe76). Prompt hashes: verifier 15965a687f74ac3f,
  A 0511e15c1b825deb, B 48531747adc577de (before the relation list is added).
- Mapping: relation map v1.2 (5e7690f), SHA-256 cf78c52e082ff611.... Frozen before test output.
- Scorer: unmodified `run_eval.py` at 50a3d255.

## Outcomes and analysis
- Primary contrast: C - B on the official filtered `avg_f1`, raw relation names. The official
  scorer stays unchanged.
- Estimate and interval: recompute unrounded sentence F1 from the scorer's filtered triples.
  Average sentences within each ontology, then weight the five ontologies and three repeats
  equally.
- Reported separately: mapped official scores and unfiltered field-wise strict P/R/F1.
- All 100 sentences stay in the denominator of every repeat. Failures and unrecovered
  truncations score as no prediction. Valid empty graphs are counted separately. Recovered
  graphs are kept.
- A missing ID or repeat blocks the comparison.
- D is compared with repeat 1 only.

### Interval
Paired bootstrap: within each ontology, resample whole source groups with replacement (same number
of groups), keeping all paired methods and repeats together. A group drawn twice counts its
sentences twice in the ontology mean. 10,000 draws, seed 42, 95% percentile interval.
Code: `src/motallebzadeh_nir/analysis.py`, checked on synthetic data only.

### Decision (percentage points, C - B)
| Result | Condition |
|---|---|
| promising | estimate >= +2 and lower bound > 0 |
| below target | upper bound < +2 |
| inconclusive | otherwise |

Evidence for a gain of at least 2 points needs the lower bound to reach +2. An inconclusive
interval does not show that the methods are equivalent.

### Cost
Total tokens are actual input plus output of every attempt, including repairs and retries. C is
charged A plus verification; project spend counts the shared A once. The incremental tokens of C
over B are reported next to the F1 result. Unknown usage blocks a cost verdict.

### Secondary reading from #49
#49 states the contrast as B - C with a 2-point margin and rho = mean tokens B / mean tokens C.
B - C is the negative of C - B, so "B is not worse by 2 points or more" (lower bound of B - C
above -2) is the same as "below target" above. B meets both #49 criteria only if, in addition, the
upper bound of rho is below 1 with reconciled costs. rho uses the same bootstrap draws.
Open: #49 names seed 2027, the #18 review seed 42. This draft uses 42 until confirmed.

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

Without any additional past spend and with unchanged A-C forecasts, D breaks even at about
13,760 raw tokens per sentence before the 20% reserve. This does not raise the D stage ceiling.

### Retry and output-limit sensitivity (scenarios, with 20% reserve, headroom 250,209)
| Scenario | Added tokens | Headroom left |
|---|---|---|
| +100 tokens per B and verifier outcome | 72,000 | 178,209 |
| 5% of all forecast calls repeated | 129,590 | 120,619 |
| 10% of all forecast calls repeated | 259,180 | -8,971 |
| 5% of A answers use 2,048 more tokens (15 of 300) | 36,864 | 213,345 |

Unknown past spend is in none of these.

### v2 prompt sensitivity (offline estimate, not measured)
System prompts in bytes, v1 -> v2: A 334 -> 334, B 798 -> 915, verifier 700 -> 686. Counting one
token per added byte as a deliberately high figure, B adds at most 117 x 300 = 35,100 input tokens,
42,120 with reserve, so headroom would fall from 250,209 to 208,089. The shorter verifier prompt is
not credited. Not covered: changed output length under v2, repair messages, and A's output limit of
4,096 instead of 2,048, which matters only for answers that would have been cut at 2,048.

### Limits and guard
4,000 requests and 24 hours per run for A-C are provisional. Before every request the guard must
reserve a verified upper bound against the gateway quota and the stage and project balances,
including outstanding requests and DSPy fallbacks, and keep the reservation if usage is unknown.
In place for A-C: worst-case reservation, stop while past use or quota is unknown, no hidden
client retries, stop on an interrupted row, a time limit that survives restarts.
D: scripts/dev/kggen_guard.py sends every DSPy request, fallbacks included, through the same
guard; checked offline only. Proposed per D sentence: 40 requests and 600 s, checked before each
request, with no transport retries. A sentence over a limit fails and stays in the denominator.
The 4,000-request limit is shared by all four methods.

### Enforcement details
- Seed 42 for every bootstrap (#18, #49); extraction seeds as above, sent by the guarded LM for D.
- Ties: estimate, percentiles and rho are rounded to 9 decimals before any comparison.
- A resumed run may lower but not raise a ceiling. D attempts and start time come from the ledger.
- A reply with 0 input and 0 output tokens counts as unknown usage.
- No administrative quota applies (#45, 29 December). LiteLLM is used outside working hours only;
  the runner does not enforce the hours.
- Limits are stop rules and do not guarantee completion: D alone could use all 4,000 requests.

## Stop rule
Stop before the next request when a limit is reached, when settings or the fingerprint differ,
or when a ledger is inconsistent. Stop if any upper bound is missing or the full plan no longer fits. No smaller sample or model
substitution without a new decision.

## Open before "go"
1. Sign-off of checkpoint, settings, decision rule and limits.
2. Reviews of #14/#43 and of the #45/#46 fixes.
3. KGGen under the guard; official scoring per repeat; D run on fixtures; real evaluation inputs
   loaded and checked against the manifest.
4. Past usage and remaining quota reconciled with the gateway.
5. KGGen output-limit pilot (needs separate call authorization): D keeps 4,096 unless agreed.

## Decision
| Date | Decision | Supervisor | Curator |
|---|---|---|---|
| | | | |

## GO and live run (29 December 2026)

This section replaces the earlier HOLD, token cap, stage limits and prior-usage block.

- GO from the supervisor, relayed by the author: no token limit; live runs only outside Moscow
  working hours, on weekends and public holidays; record all usage including retries and
  failures; keep unknown usage marked; validate the live runner with a small pilot first.
- Working hours are not defined in the GO. The runner treats 09:00-20:00 Moscow time on working
  days as closed. 31 December 2026 to 10 January 2027 are days off in Russia.
- Entry point: `scripts/run_eval.py`. The pilot uses one development sentence per ontology and
  one repeat. The full run starts only after a passing pilot with the same code.
- Safety limits (not a budget): 12,000 requests in total; 100 requests and 1,800 s per D sentence.
- Scores: official original names (primary), mapped names, and strict sentence-level scores for
  both (secondary). Some mapping aliases come from development outputs.
