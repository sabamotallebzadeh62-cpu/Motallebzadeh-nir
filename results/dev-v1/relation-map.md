# Relation map v1.2 (#43), exploratory

Map SHA-256: `cf78c52e082ff611c9837813512177a860b392ef5bd6971fcfadcc81e3cf77a8`
5 matched development sentences, one per ontology. No model calls.
D outcomes: ok 4, valid_empty 0, recovered 0, truncated 1, failed 0.
All sentences stay in the denominator; truncated and failed ones count as no prediction.
No unit or entity normalisation beyond case, spaces and underscores.
PID coverage is not entity-type compatibility. Only the value format is checked.
Some aliases come from the outputs of these same sentences: D is likely optimistic.
Per-ID replay data: `relation-map-extract.jsonl`.

| Method | Names | Official P/R/F1 | Unfiltered P/R/F1 | Schema coverage | Unmatched |
|---|---|---|---|---|---|
| A | original | 0.57/0.47/0.51 | 0.53/0.47/0.49 | 13/13 | 0 |
| A | mapped | 0.57/0.47/0.51 | 0.53/0.47/0.49 | 13/13 | 0 |
| B | original | 0.53/0.40/0.45 | 0.50/0.40/0.44 | 11/11 | 0 |
| B | mapped | 0.53/0.40/0.45 | 0.50/0.40/0.44 | 11/11 | 0 |
| C | original | 0.57/0.47/0.51 | 0.53/0.47/0.49 | 13/13 | 0 |
| C | mapped | 0.57/0.47/0.51 | 0.53/0.47/0.49 | 13/13 | 0 |
| D | original | 0.00/0.00/0.00 | 0.05/0.07/0.06 | 0/12 | 12 |
| D | mapped | 0.40/0.33/0.35 | 0.37/0.33/0.34 | 8/12 | 4 |

Names left unmapped: ont_11_meanoftransportation: is in, ont_5_athlete: plays for
