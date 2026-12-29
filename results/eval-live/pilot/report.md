# Evaluation report, split `dev`

5 sentences, 1 repeat(s) of A, B, C; D is KGGen.
Failed and truncated sentences stay in the denominator.
Official original names are the primary measure; mapped and strict are secondary.
Some mapping aliases come from development outputs.

| Method | Repeat | Names | Official P/R/F1 | Strict P/R/F1 |
|---|---|---|---|---|
| A | 1 | original | 0.57/0.47/0.51 | 0.53/0.47/0.49 |
| B | 1 | original | 0.63/0.47/0.53 | 0.60/0.47/0.52 |
| C | 1 | original | 0.63/0.47/0.53 | 0.60/0.47/0.52 |
| D | 1 | original | 0.00/0.00/0.00 | 0.05/0.07/0.06 |
| A | 1 | mapped | 0.57/0.47/0.51 | 0.53/0.47/0.49 |
| B | 1 | mapped | 0.63/0.47/0.53 | 0.60/0.47/0.52 |
| C | 1 | mapped | 0.63/0.47/0.53 | 0.60/0.47/0.52 |
| D | 1 | mapped | 0.60/0.27/0.36 | 0.25/0.27/0.26 |

## C minus B (points) and token ratio rho = B / C

- original: `{"delta_c_minus_b": 0.0, "interval": [0.0, 0.0], "delta_b_minus_c": -0.0, "interval_b_minus_c": [-0.0, -0.0], "decision": "below target", "gain_of_margin_shown": false, "rho": 0.6601886253215205, "rho_interval": [0.660188625, 0.660188625], "b_meets_49": true}`
- mapped: `{"delta_c_minus_b": 0.0, "interval": [0.0, 0.0], "delta_b_minus_c": -0.0, "interval_b_minus_c": [-0.0, -0.0], "decision": "below target", "gain_of_margin_shown": false, "rho": 0.6601886253215205, "rho_interval": [0.660188625, 0.660188625], "b_meets_49": true}`

## Usage (all attempts)

| Method | Requests | Input | Output | Unknown |
|---|---|---|---|---|
| A | 5 | 1509 | 2240 | 0 |
| B | 5 | 2084 | 4846 | 0 |
| C | 5 | 1572 | 5176 | 0 |
| D | 75 | 30991 | 24394 | 0 |

Input and output are known subtotals; C excludes the A call it reuses.
