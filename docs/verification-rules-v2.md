# Verification rules v2 (#42)

One definition, `EVIDENCE_RULES` in `verification_types.py`, is used by B and C.
v1 is preserved at commit 1c6c04e. v1 costs and scores are not v2 measurements.

| Prompt | Version | SHA-256 |
|---|---|---|
| B system prompt, without the ontology relation line | one-call-v2 | `d0d1ed9d088554498b51e4f95cdd03442d8001264b636f7ea822aa4f0b1d0004` |
| C system prompt | verifier-v2 | `21e386845cdf70d6f129eba44ad5a53ed46189896d3b6c59b5a0a980951205ff` |

Both: temperature 0, max output 4096, one format repair, the same whitespace normalisation,
and a nonempty source quote for every accepted triple. Neither asks for a written reason.

## Remaining differences

- B generates candidates and filters them in one call. It returns only supported triples,
  so its rejected candidates cannot be observed.
- C receives the triples saved by A (without A's quotes), in batches of up to 10,
  and returns a decision for every ID. It only filters A.
- B's run adds the ontology relation list to its prompt. C does not get that list.
- B is told not to rename relations, merge entities or add facts.
- Output formats differ: B returns triples, C returns decisions. The final triples have the
  same fields. A triple kept by C carries the verifier's quote; A's quote stays in A's log.

## Retry policy

B and C retry connection, rate-limit and server errors up to `llm_max_retries` times per request,
and allow one format repair. A failed attempt has unknown usage. C repairs per batch of up to 10.

A difference between B and C is a difference between these two pipelines as a whole; it is not
evidence about one component.
