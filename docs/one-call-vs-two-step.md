# One-call control (B) and two-step method (C), rules v2

Issues: #15, #42. Details and prompt hashes: `verification-rules-v2.md`.

## Same in both
- Source text and model (from `.env`), temperature 0, max output 4096 per request.
- One definition of the evidence rules; a supported triple needs a nonempty source quote.
- The same transport retry policy and one format repair.

## Different
- Candidates: B generates and filters them in one call; C filters the saved triples of A.
- Ontology: B's prompt lists the allowed relations; C's does not.
- Batching: B answers once per sentence; C in batches of up to 10 candidates.
- Output: B returns supported triples; C returns a decision for every candidate ID.

B versus C therefore compares two complete workflows. It does not show the effect of one
component, of graph structure or of written rationales. Each of those needs its own control.
