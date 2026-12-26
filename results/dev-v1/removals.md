# Triples removed by the development verifier (#41)

Preliminary: 30 development sentences, 1 repeat, saved outputs only. Record-level check and
quotes: `removals-audit.md`. C adds a second verification prompt over saved A candidates, so this
comparison says nothing about an effect of graph structure.

| Removed triple | Reading | Effect on scores |
|---|---|---|
| Buick, successor, Pontiac (train_199) | Annotation ambiguity. Train 167 and 199 state opposite directions with the same gold triple. | The only change in A -> C (F1 +0.556 points, recall unchanged). Not evidence of a factual correction. |
| Alan B Miller Hall, architect, Robert A M Stern (train_127) | Likely false rejection if "designer" counts as "architect"; no written annotation rule settles this. | None measured: exact scoring fails on punctuation, but useful information may be lost. |
| Aleksandr Prudnikov, currentclub, FC Kuban Krasnodar (train_181) | Ambiguous. "Also plays for" supports an affiliation, not clearly the current club. | None: the official filter already excludes `currentclub` here. |

A quote-presence filter on A removes only one of these three (Miller Hall), plus two triples that
C kept.

## Score change per removal (A -> C, that sentence only)

| Removed triple | A P/R/F1 | C P/R/F1 | Delta P/R/F1 |
|---|---|---|---|
| Buick (train_199) | 0.500/0.500/0.500 | 1.000/0.500/0.667 | +0.500/+0.000/+0.167 |
| Miller Hall (train_127) | 0.000/0.000/0.000 | 0.000/0.000/0.000 | +0.000/+0.000/+0.000 |
| Kuban (train_181) | 0.500/0.333/0.400 | 0.500/0.333/0.400 | +0.000/+0.000/+0.000 |
