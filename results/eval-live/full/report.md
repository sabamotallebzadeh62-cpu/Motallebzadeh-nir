# Evaluation report, split `eval`

100 sentences, 3 repeat(s) of A, B, C; D is KGGen.
Failed and truncated sentences stay in the denominator.
Official original names are the primary measure; mapped and strict are secondary.
Some mapping aliases come from development outputs.

| Method | Repeat | Names | Official P/R/F1 | Strict P/R/F1 |
|---|---|---|---|---|
| A | 1 | original | 0.45/0.38/0.40 | 0.38/0.38/0.38 |
| A | 2 | original | 0.44/0.38/0.40 | 0.38/0.38/0.37 |
| A | 3 | original | 0.42/0.36/0.38 | 0.36/0.36/0.36 |
| B | 1 | original | 0.39/0.32/0.34 | 0.34/0.32/0.32 |
| B | 2 | original | 0.41/0.36/0.37 | 0.36/0.36/0.36 |
| B | 3 | original | 0.42/0.36/0.38 | 0.37/0.36/0.36 |
| C | 1 | original | 0.45/0.38/0.40 | 0.38/0.38/0.38 |
| C | 2 | original | 0.44/0.37/0.40 | 0.38/0.37/0.37 |
| C | 3 | original | 0.42/0.36/0.38 | 0.36/0.36/0.36 |
| D | 1 | original | 0.00/0.00/0.00 | 0.01/0.01/0.01 |
| A | 1 | mapped | 0.45/0.38/0.40 | 0.38/0.38/0.38 |
| A | 2 | mapped | 0.44/0.38/0.40 | 0.38/0.38/0.37 |
| A | 3 | mapped | 0.42/0.36/0.38 | 0.36/0.36/0.36 |
| B | 1 | mapped | 0.39/0.32/0.34 | 0.34/0.32/0.32 |
| B | 2 | mapped | 0.41/0.36/0.37 | 0.36/0.36/0.36 |
| B | 3 | mapped | 0.42/0.36/0.38 | 0.37/0.36/0.36 |
| C | 1 | mapped | 0.45/0.38/0.40 | 0.38/0.38/0.38 |
| C | 2 | mapped | 0.44/0.37/0.40 | 0.38/0.37/0.37 |
| C | 3 | mapped | 0.42/0.36/0.38 | 0.36/0.36/0.36 |
| D | 1 | mapped | 0.16/0.07/0.09 | 0.07/0.07/0.07 |

## C minus B (points) and token ratio rho = B / C

- original: `{"delta_c_minus_b": 2.703968254, "interval": [0.320526687, 5.225951315], "delta_b_minus_c": -2.703968254, "interval_b_minus_c": [-5.225951315, -0.320526687], "decision": "promising", "gain_of_margin_shown": false, "rho": null, "rho_interval": null, "b_meets_49": null}`
- mapped: `{"delta_c_minus_b": 2.703968254, "interval": [0.320526687, 5.225951315], "delta_b_minus_c": -2.703968254, "interval_b_minus_c": [-5.225951315, -0.320526687], "decision": "promising", "gain_of_margin_shown": false, "rho": null, "rho_interval": null, "b_meets_49": null}`

## Usage (all attempts)

| Method | Requests | Input | Output | Unknown |
|---|---|---|---|---|
| A | 300 | 91800 | 176014 | 0 |
| B | 302 | 126300 | 395509 | 2 |
| C | 300 | 101492 | 230667 | 0 |
| D | 1868 | 815945 | 542425 | 0 |

Input and output are known subtotals; C excludes the A call it reuses.
