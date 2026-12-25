# Relation map v1.1 (#43), exploratory

Map SHA-256: `555b2924d48fb12e43c01d6e554c01a06c1dc8f3498354fdb0674e7d016ca25f`
Five matched development sentences, one per ontology. No model calls.
D is the clustered KGGen graph; its one failed sentence counts as an empty prediction.
No unit or entity normalisation beyond case, spaces and underscores.
Type check: a renamed triple needs a digit for number or date ranges, and a non-numeric
object for entity ranges. Predictions carry no entity types, so classes are not verified.
Five sentences only; some rules come from these KGGen outputs: D is likely optimistic.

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
