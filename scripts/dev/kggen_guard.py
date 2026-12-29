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
        used = {
            "model": self.model.removeprefix("openai/"),
            "temperature": kwargs.get("temperature", self.kwargs.get("temperature")),
            "seed": kwargs.get("seed", self.kwargs.get("seed")),
        }
        return self.guard.guarded(
            lambda: send(prompt=prompt, messages=messages, **kwargs), prompt, messages, limit, used
        )


def generator(guard: Any, model: str, seed: int, **kwargs: Any):
    """A generate(text) for eval_runner.run_kggen. KGGen itself takes no seed; the LM does."""
    kg = KGGen(model=model, **kwargs)
    kg.lm = GuardedLM(guard, model, seed=seed, **kwargs)

    def generate(text: str):
        graph = kg.generate(input_data=text)
        raw = [list(t) for t in graph.relations]
        return raw, [list(t) for t in kg.cluster(graph).relations]

    return generate
