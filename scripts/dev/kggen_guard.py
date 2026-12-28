"""KGGen under the project guard: every DSPy request, fallbacks included, is reserved first.

No entry point. kg_gen and dspy come from requirements-kggen.txt.
"""

from typing import Any

import dspy
from kg_gen import KGGen


class GuardedLM(dspy.LM):
    def __init__(self, guard: Any, model: str, **kwargs: Any) -> None:
        super().__init__(model, **(kwargs | {"cache": False, "num_retries": 0, "max_retries": 0}))
        self.guard = guard

    def forward(self, prompt=None, messages=None, **kwargs):
        limit = kwargs.get("max_tokens") or self.kwargs.get("max_tokens")
        send = super().forward
        return self.guard.guarded(
            lambda: send(prompt=prompt, messages=messages, **kwargs), prompt, messages, limit
        )


def generator(guard: Any, model: str, **kwargs: Any):
    """A generate(text) for eval_runner.run_kggen."""
    kg = KGGen(model=model, **kwargs)
    kg.lm = GuardedLM(guard, model, **kwargs)

    def generate(text: str):
        graph = kg.generate(input_data=text)
        raw = [list(t) for t in graph.relations]
        return raw, [list(t) for t in kg.cluster(graph).relations]

    return generate
