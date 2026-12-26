"""Turn saved KGGen records into the common triple format and label call stages (#14)."""

from typing import Any

from kggen_outcome import outcome, usable

from motallebzadeh_nir.extraction_types import Triple, make_triple_id


def adapt(triples: list[list[str]], document_id: str) -> list[dict[str, Any]]:
    """Common Triple contract with stable IDs. Direction and relation text are not changed."""
    out: dict[str, dict[str, Any]] = {}
    for item in sorted(triples):
        if len(item) != 3:
            raise ValueError(f"not a triple: {item}")
        subject, predicate, obj = item
        triple = Triple(
            triple_id=make_triple_id(document_id, subject, predicate, obj),
            document_id=document_id,
            subject=subject,
            predicate=predicate,
            object=obj,
        )
        out.setdefault(triple.triple_id, triple.model_dump(mode="json"))
    return list(out.values())


def graphs(record: dict[str, Any]) -> dict[str, Any]:
    """Graphs before and after clustering. An unusable sentence has no clustered graph."""
    result = outcome(record)
    keep = usable(result)
    return {
        "id": record["id"],
        "status": "ok" if keep else "failed",
        "outcome": result,
        "raw": adapt(record["raw_triples"], record["id"]),
        "clustered": adapt(record["triples"], record["id"]) if keep else None,
    }


def stage(call: dict[str, Any]) -> str:
    """The first line of the task objective in the system prompt."""
    system = call["messages"][0]["content"]
    _, found, rest = system.partition("your objective is:")
    lines = [line.strip() for line in rest.splitlines() if line.strip()]
    return lines[0][:90] if found and lines else "unknown"
