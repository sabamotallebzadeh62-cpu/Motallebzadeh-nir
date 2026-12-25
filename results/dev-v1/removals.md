# Triples removed by the development verifier (#41)

30 development sentences, 1 repeat. C is a subset of A (checked): 91 -> 88.
Evidence: `data/dev_run/C.jsonl` (decisions) and `data/logs/<A run>/extraction_raw.jsonl`.

| Sentence / triple ID / A run | Removed triple | Verifier | Gold match | Passes relation filter | Sentence P/R/F1, A -> C | Judgment |
|---|---|---|---|---|---|---|
| ont_11_meanoftransportation_train_199 / 668f51983d06 / 6201b607 | Buick, successor, Pontiac | unsupported | No (gold has Pontiac, successor, Buick) | Yes | .50/.50/.50 -> 1.0/.50/.67 | Direction convention: mismatches gold, but true if read as "Buick's successor is Pontiac" |
| ont_4_building_train_127 / 7fe9f956bba5 / 7be12f7e | Alan B Miller Hall, architect, Robert A M Stern | uncertain | In gold, but punctuation differs (B., A. M.) | Yes | 0/0/0 -> 0/0/0 | Wrong removal: "designer" of a building supports "architect"; formatting mismatch |
| ont_5_athlete_train_181 / 1b4ef26e24fe / 84a6c5c1 | Aleksandr Prudnikov, currentclub, FC Kuban Krasnodar | uncertain | Gold uses "club" | No | .50/.33/.40 -> .50/.33/.40 | Wrong removal in my view: the text says he also plays there; relation name mismatch |

## Offline quote-presence check on A
An exact-substring filter on A's quotes would remove the Miller Hall triple, plus two triples that C kept
(ont_5_athlete_train_88 / 9e7fff3abb45, ont_8_celestialbody_train_51 / 691d77d9ca35).
It would not remove the other two. Its effect on scores was not computed.

## Conclusion
The whole F1 gain of C over A (about 0.55 points) comes from the Buick case, which depends on relation direction.
These three cases do not show that the verifier improves factual accuracy.

## Genuine errors vs annotation ambiguity
Checked against the source sentence and the gold triples.

| Removed triple | Class | Why |
|---|---|---|
| Buick, successor, Pontiac | Annotation ambiguity | The text supports the relation; only the direction convention of "successor" differs from gold |
| Alan B Miller Hall, architect, Robert A M Stern | Genuine verifier error | "designer" of a building supports "architect", and gold contains the fact |
| Aleksandr Prudnikov, currentclub, FC Kuban Krasnodar | Ambiguity (relation choice) | The text says he also plays there; gold records it as "club" |

None of the three is clearly a genuine extraction error.
