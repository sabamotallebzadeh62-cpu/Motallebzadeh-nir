"""Which sentences a verifier run may skip (#42, #46)."""

from typing import Any


def finished(saved: list[dict[str, Any]], parents: dict[str, str], version: str) -> set[str]:
    """Validate saved rows against this version and the A run of each sentence."""
    done: set[str] = set()
    for row in saved:
        i = row["document_id"]
        if row["prompt_version"] != version:
            raise ValueError(f"{i}: saved by {row['prompt_version']}, not {version}")
        if parents.get(i) != row["a_run_id"]:
            raise ValueError(f"{i}: saved for a different A run")
        if i in done:
            raise ValueError(f"{i}: saved twice")
        done.add(i)
    return done
