"""Check that a verifier record belongs to its A run and only filters it (#41)."""

from typing import Any

SAME = ("triple_id", "subject", "predicate", "object")
LABELS = {"supported", "unsupported", "uncertain"}


def squash(text: str) -> str:
    return " ".join(text.split())


def check_record(a_row: dict[str, Any], a_run: str, c_row: dict[str, Any], text: str) -> None:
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
    calls = {x.get("call_id"): x for x in c_row.get("calls") or []}
    need(len(calls) == len(c_row.get("calls") or []), "duplicate call ID")
    for d in decisions.values():
        need(d.get("decision") in LABELS, "unknown decision label")
        need(d.get("chunk_id") == a_row["chunk_id"], "decision from another chunk")
        call = calls.get(d.get("call_id"))
        need(bool(d.get("call_id")) and call is not None, "missing or foreign call ID")
        assert call is not None
        need(call.get("outcome") == "ok", "decision from an unsuccessful call")
        for field in ("document_id", "chunk_id"):
            need(call.get(field) == a_row[field], f"call has another {field}")
        quote = d.get("evidence")
        need(quote is None or isinstance(quote, str), "quote is not text")
        if d["decision"] == "supported":
            found = bool(quote and squash(quote)) and squash(quote) in squash(text)
            need(found, "supported quote is not in the source")
    for call_id, call in calls.items():
        if call.get("outcome") == "ok":
            answered = sum(d["call_id"] == call_id for d in decisions.values())
            need(call.get("n_triples") == answered, "call size differs from its decisions")
    supported = [i for i in candidates if decisions[i]["decision"] == "supported"]
    kept = c_row["verified_triples"]
    need([t["triple_id"] for t in kept] == supported, "kept triples are not the supported ones")
    for t in kept:
        need(all(t[k] == candidates[t["triple_id"]][k] for k in SAME), "a triple was changed")
