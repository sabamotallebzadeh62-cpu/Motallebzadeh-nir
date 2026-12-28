# KGGen check on five development texts (#14)

kg-gen 0.4.0, dspy 3.0.3, iairlab/qwen3.8-27b, temperature 0, max output 4096, cache off,
no transport retries. One sorted-first ID per ontology. Gateway logs were not checked, so only
forward calls are counted.

- Known total: 58,359 tokens, matching the earlier report; no unknown usage.
- ont_8_celestialbody_train_19 failed: call 3 of 3 (clustering) hit the output limit.
  No later call recovered it. Its raw graph (3 triples) is kept; there is no clustered graph.
- KGGen received the text only. A and B also received the ontology relation list.
- Files: `kggen-audit.csv` (per call), `kggen-graphs.jsonl` (before and after clustering).

## Cost by stage

| Stage | Calls | Input | Output |
|---|---|---|---|
| Extract key entities from the source text. Extracted entities are subjects or objects. | 5 | 1504 | 3086 |
| Extract subject-predicate-object triples from the source text. | 5 | 2702 | 4340 |
| Find one cluster of related items from the list. | 65 | 26167 | 16408 |
| Validate if these items belong in the same cluster. | 8 | 3064 | 1088 |

Outcome per sentence (`kggen-graphs.jsonl`): ok, valid_empty, recovered, truncated or failed.
A final graph is kept for the first three. Triples follow the common contract and have IDs.
Unknown input and output usage are counted separately. These are forward calls, not HTTP attempts.
