import json
import os
import sys
import time
from pathlib import Path

import dspy
from dotenv import load_dotenv
from kg_gen import KGGen

MAX_CALLS = 40  # safety cap per sentence
calls = []


class LoggedLM(dspy.LM):
    def forward(self, prompt=None, messages=None, **kwargs):
        if len(calls) >= MAX_CALLS:
            raise RuntimeError("call cap reached")
        entry = {"messages": messages or prompt, "time": time.time()}
        calls.append(entry)
        try:
            resp = super().forward(prompt=prompt, messages=messages, **kwargs)
        except Exception as e:
            entry["error"] = f"{type(e).__name__}: {e}"
            raise
        usage = dict(resp.usage or {})
        entry["input_tokens"] = usage.get("prompt_tokens")
        entry["output_tokens"] = usage.get("completion_tokens")
        entry["response"] = resp.choices[0].message.content
        entry["finish_reason"] = resp.choices[0].finish_reason
        return resp


load_dotenv(".env")
model = "openai/" + os.environ["EXTRACTOR_MODEL"]
kg = KGGen(
    model=model,
    api_key=os.environ["LLM_API_KEY"],
    api_base=os.environ["LLM_BASE_URL"],
    temperature=0.0,
    max_tokens=4096,
)
kg.lm = LoggedLM(
    model,
    api_key=os.environ["LLM_API_KEY"],
    api_base=os.environ["LLM_BASE_URL"],
    temperature=0.0,
    max_tokens=4096,
    seed=int(os.environ["SEED"]),
    cache=False,
    num_retries=0,
)

with open("data/prepared/text2kgbench/dev_inputs.jsonl") as fh:
    rows = [json.loads(line) for line in fh]
first = {}
for r in sorted(rows, key=lambda r: r["id"]):
    first.setdefault(r["ontology"], r)

out = Path("data/dev_run/kggen.jsonl")
out.parent.mkdir(parents=True, exist_ok=True)
done = set()
if out.exists():
    done = {json.loads(s)["id"] for s in out.read_text().splitlines()}
limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(first)

for r in list(first.values())[:limit]:
    if r["id"] in done:
        continue
    calls.clear()
    rec = {"id": r["id"], "status": "ok", "triples": [], "raw_triples": []}
    try:
        graph = kg.generate(input_data=r["text"])
        rec["raw_triples"] = [list(t) for t in graph.relations]
        rec["triples"] = [list(t) for t in kg.cluster(graph).relations]
    except Exception as e:
        rec["status"] = "failed"
        rec["error"] = f"{type(e).__name__}: {e}"
    rec["calls"] = list(calls)
    # KGGen may carry on after a cut-off answer, so the call log decides, not only exceptions
    if any(c.get("finish_reason") == "length" for c in calls):
        rec["status"], rec["triples"] = "failed", []
        rec.setdefault("error", "truncated: a call hit max_tokens")
    with out.open("a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")
    tin = sum(c.get("input_tokens") or 0 for c in calls)
    tout = sum(c.get("output_tokens") or 0 for c in calls)
    unknown = sum(c.get("input_tokens") is None for c in calls)
    print(r["id"], rec["status"], "calls", len(calls), "in", tin, "out", tout, "unknown", unknown)
    for t in rec["triples"]:
        print("   ", t)
    if rec["status"] == "failed":
        print("   ", rec["error"][:300])
