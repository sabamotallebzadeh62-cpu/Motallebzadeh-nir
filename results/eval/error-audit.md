# Error audit (#50)

Repeat 1, original names, saved outputs only. Eligible: C changed A, or a method has status
`failed`. 8 sentences are eligible and all 8 are inspected (fewer than 20), seed 2027.
One KGGen row with status `valid_empty` is not counted as a failure.

Judgments in the CSV are AI suggestions made with gold visible. `own_judgment` is for the
author, who should read the source (`error_audit.py --show`) before the suggestions.

## Observations (suggested)

- No verifier removal in this sample is a clearly helpful rejection. Both removals
  (`ont_5_athlete_test_23`, `ont_3_airport_test_17`) are facts present in gold, with wording
  that leaves some doubt.
- All B failures and the one C failure hit the output limit (`finish_reason=length`).
- `ont_11_meanoftransportation_test_32` shows an error the verifier kept (placeholder subject).
- Several differences come from annotation or formatting, not from wrong facts.

These examples do not estimate how often each case occurs.

## Verifier removals over all three repeats

Excluding the failed C row, C removed 9 of 913 A triples (4 distinct facts). 6 removals
(2 facts) are in gold; 3 (2 facts, in `ont_4_building_test_65` and `_76`) are not.
The earlier figure of 12 of 916 also counted the 3 triples lost to the failed call.
