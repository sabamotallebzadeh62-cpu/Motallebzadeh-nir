# A and C reconciliation (#41)

Every C record matches its A run, with one decision per candidate and no changed triple.
Triples before the official filter: 91 -> 88.
After the filter and deduplication: 77 -> 75.

Cases removed by C or failing an exact quote check on A:

| Sentence | Triple ID | Triple | A quote | C decision | C reason | C quote | C call |
|---|---|---|---|---|---|---|---|
| ont_11_meanoftransportation_train_199 | 668f51983d06 | Buick / successor / Pontiac | "Pontiac, which is a successor of Buick" | unsupported | The text says Pontiac is a successor of Buick, not that Buick is a successor of Pontiac. | "Pontiac, which is a successor of Buick" | 28a01ef4f861 |
| ont_4_building_train_127 | 7fe9f956bba5 | Alan B Miller Hall / architect / Robert A M Stern | "The designer of Alan B Miller Hall ... was Robert A M Stern" | uncertain | The text says Robert A M Stern was the designer, but does not explicitly state he was the architect. | "The designer of Alan B Miller Hall, located in Virginia, was Robert A M Stern." | d12dce5736f0 |
| ont_5_athlete_train_181 | 1b4ef26e24fe | Aleksandr Prudnikov / currentclub / FC Kuban Krasnodar | "he also plays for FC Kuban Krasnodar" | uncertain | The text says he also plays for FC Kuban Krasnodar, but does not explicitly identify it as his current club, and it also says his club is FC Spartak Moscow. | null | f9643bb553a0 |
| ont_5_athlete_train_88 | 9e7fff3abb45 | Aleksandr Prudnikov / currentclub / FC Spartak Moscow | "Aleksandr Prudnikov plays for ... FC Spartak Moscow" | supported | The text states that Aleksandr Prudnikov plays for FC Spartak Moscow. | "Aleksandr Prudnikov plays for FC Alania Vladikavkaz and FC Spartak Moscow" | b3b4196a8f68 |
| ont_8_celestialbody_train_51 | 691d77d9ca35 | NR Pogson / discovered / 107 Camilla | "NR Pogson ... discovered 107 Camilla" | supported | The text explicitly states that NR Pogson discovered 107 Camilla. | "NR Pogson, who was born in Nottingham, discovered 107 Camilla" | 95c47fb91b88 |
