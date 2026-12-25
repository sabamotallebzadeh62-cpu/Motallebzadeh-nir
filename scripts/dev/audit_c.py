"""Check that a verifier record belongs to its A run and only filters it (#41)."""

from typing import Any

SAME = ("triple_id", "subject", "predicate", "object")


def check_record(a_row: dict[str, Any], a_run: str, c_row: dict[str, Any]) -> None:
    def need(ok: bool, what: str) -> None:
        if not ok:
            raise ValueError(f"{c_row.get('document_id')}: {what}")

    need(c_row["a_run_id"] == a_run, "wrong parent A run")
    for field in ("document_id", "chunk_id"):
        need(c_row[field] == a_row[field], f"{field} differs from A")
    need(c_row["status"] == "ok", "verifier record is not ok")
    candidates = {t["triple_id"]: t for t in a_row["triples"]}
    need(len(candidates) == len(a_row["triples"]), "duplicate candidate ID")
    need(c_row["n_input"] == len(candidates), "n_input differs from A")
    decisions = {d["triple_id"]: d for d in c_row["decisions"]}
    need(len(decisions) == len(c_row["decisions"]), "duplicate decision")
    need(set(decisions) == set(candidates), "missing or extra decision")
    for d in decisions.values():
        need(d["document_id"] == a_row["document_id"], "decision from another sentence")
    supported = [i for i in candidates if decisions[i]["decision"] == "supported"]
    kept = c_row["verified_triples"]
    need([t["triple_id"] for t in kept] == supported, "kept triples are not the supported ones")
    for t in kept:
        need(all(t[k] == candidates[t["triple_id"]][k] for k in SAME), "a triple was changed")
