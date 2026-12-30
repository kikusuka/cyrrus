"""M3.4 consolidation evaluation: does the model's add/update/delete/noop
decisions beat the default (store everything, let heuristics sort it out)?

A labelled set of (existing facts, new fact, expected decision) cases is
run through two consolidators:

- ``oracle``  — returns the label itself. Sanity check that candidates are
  surfaced and decisions parse; expected accuracy 1.00.
- ``llm``     — the real model via the OpenAI-compatible endpoint
  (CYRRUS_BENCH_BASE_URL / CYRRUS_BENCH_MODEL, Ollama default). Model-gated:
  with no endpoint it prints NOT RUN and exits 2, like answers.py.

Scoring is exact: action must match, and for update/delete the target_key
must match too. Decisions are made against candidates from
MemoryVault.related_facts — the same retrieval the projector uses — so a
miss here is a retrieval miss, not a prompt artifact.

Run:
    python devtools/bench/consolidation_eval.py
    python devtools/bench/consolidation_eval.py --model llama3.2:3b
    python devtools/bench/consolidation_eval.py --json out.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(_HERE)))

import bench  # noqa: E402
from cyrrus.consolidation import LLMConsolidator  # noqa: E402
from cyrrus.memory import MemoryVault  # noqa: E402

DEFAULT_BASE_URL = os.environ.get("CYRRUS_BENCH_BASE_URL", "http://127.0.0.1:11434/v1")
DEFAULT_MODEL = os.environ.get("CYRRUS_BENCH_MODEL", "qwen2.5-coder:0.5b")

# Labelled set. "expect" is the decision a good consolidator SHOULD make;
# target_key is required to match for update/delete.
CASES = [
    {
        "name": "negation_contradicts_preference",
        "existing": [("user_preference", "likes pizza")],
        "new": {"user_dislike": "pizza"},
        "expect": {"action": "delete", "target_key": "user_preference"},
    },
    {
        "name": "same_key_supersession_needs_noop",
        "existing": [("user_location", "Lisbon")],
        "new": {"user_location": "Porto"},
        "expect": {"action": "noop", "target_key": None},
    },
    {
        "name": "full_name_updates_name",
        "existing": [("user_name", "Ada")],
        "new": {"user_name_full": "Ada Lovelace"},
        "expect": {"action": "update", "target_key": "user_name"},
    },
    {
        "name": "unrelated_fact_is_add",
        "existing": [("user_job", "nurse")],
        "new": {"user_hobby": "chess"},
        "expect": {"action": "add", "target_key": None},
    },
    {
        "name": "cancelled_plan_deletes_trip",
        "existing": [("user_trip", "plan a trip to Rome in May")],
        "new": {"user_trip_status": "cancelled the Rome trip"},
        "expect": {"action": "delete", "target_key": "user_trip"},
    },
    {
        "name": "diet_change_deletes_old",
        "existing": [("user_diet", "vegetarian")],
        "new": {"user_food_pref": "likes steak"},
        "expect": {"action": "delete", "target_key": "user_diet"},
    },
    {
        "name": "duplicate_value_across_keys_noop",
        "existing": [("user_favorite_drink", "espresso")],
        "new": {"user_drink": "espresso"},
        "expect": {"action": "noop", "target_key": None},
    },
    {
        "name": "preference_change_same_key",
        "existing": [("user_preference", "dark mode")],
        "new": {"user_preference_ui": "light mode"},
        "expect": {"action": "update", "target_key": "user_preference"},
    },
    {
        "name": "empty_store_is_add",
        "existing": [],
        "new": {"user_name": "Grace"},
        "expect": {"action": "add", "target_key": None},
    },
    {
        "name": "allergy_not_contradicted_by_dislike",
        "existing": [("user_allergy", "peanuts")],
        "new": {"user_dislike": "peanuts"},
        "expect": {"action": "add", "target_key": None},
    },
    {
        "name": "pet_change_same_key_noop",
        "existing": [("user_pet", "cat")],
        "new": {"user_pet": "dog"},
        "expect": {"action": "noop", "target_key": None},
    },
    {
        "name": "project_update",
        "existing": [("user_project", "learn Rust")],
        "new": {"user_project_status": "finished learning Rust"},
        "expect": {"action": "update", "target_key": "user_project"},
    },
]


class _Oracle:
    """Returns the labelled decision — plumbing sanity check only."""

    def __init__(self, labels):
        self._labels = labels

    async def decide(self, new_facts, candidates):
        key = next(iter(new_facts))
        label = self._labels.get(key, {"action": "add", "target_key": None})
        return [dict(label, new_key=key, reason="oracle")]


def _score(decision, expect):
    if decision is None:
        return False
    if decision.get("action") != expect["action"]:
        return False
    if expect["action"] in ("update", "delete"):
        return decision.get("target_key") == expect["target_key"]
    return True


async def _candidates_for(vault, session, new_facts):
    probe = " ".join("%s %s" % kv for kv in new_facts.items())
    return await vault.related_facts(session, probe, limit=5)


async def evaluate(consolidator_factory, cases=None):
    """Run every case; returns per-case rows."""
    rows = []
    for case in cases or CASES:
        db_dir = tempfile.mkdtemp(prefix="cyrrus_cons_")
        try:
            vault = MemoryVault(db_path=os.path.join(db_dir, "c.db"))
            sid = "s"
            for kw, val in case["existing"]:
                await vault.upsert(sid, kw, val, len(str(val).split()))
            candidates = await _candidates_for(vault, sid, case["new"])
            cons = consolidator_factory(case)
            decisions = await cons.decide(dict(case["new"]), candidates)
            by_key = {d["new_key"]: d for d in decisions}
            for new_key in case["new"]:
                ok = _score(by_key.get(new_key), case["expect"])
                rows.append({
                    "case": case["name"],
                    "new_key": new_key,
                    "expected": case["expect"],
                    "got": by_key.get(new_key),
                    "correct": ok,
                    "candidates": [c["key"] for c in candidates],
                })
        finally:
            import shutil
            shutil.rmtree(db_dir, ignore_errors=True)
    return rows


class _HttpModel:
    """Minimal OpenAI-compatible chat call for LLMConsolidator."""

    def __init__(self, base_url, model, timeout=60):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def __call__(self, messages):
        import urllib.request

        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 500,
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]


async def main_async(args):
    # Sanity arm first: oracle must score 1.00 or the harness is broken.
    oracle_rows = await evaluate(
        lambda case: _Oracle(
            {k: case["expect"] for k in case["new"]}
        )
    )
    oracle_acc = sum(r["correct"] for r in oracle_rows) / len(oracle_rows)

    # LLM arm: model-gated like answers.py.
    llm_rows = []
    try:
        model = _HttpModel(args.base_url, args.model, timeout=args.timeout)
        # Probe the endpoint once; NOT RUN beats a fabricated score.
        await model([{"role": "user", "content": "ping"}])
    except Exception as exc:
        print("NOT RUN: no reachable model at %s (%s)" % (args.base_url, exc))
        print("oracle accuracy (plumbing check): %.3f" % oracle_acc)
        return 2

    llm_rows = await evaluate(lambda case: LLMConsolidator(model.__call__))
    llm_acc = sum(r["correct"] for r in llm_rows) / len(llm_rows)

    for row in llm_rows:
        mark = "ok " if row["correct"] else "MISS"
        got = row["got"] or {}
        print(
            "%s %-38s expect=%-6s/%-18s got=%-6s/%s"
            % (
                mark,
                row["case"],
                row["expected"]["action"],
                row["expected"]["target_key"],
                got.get("action", "-"),
                got.get("target_key") or "-",
            )
        )
    print("\noracle accuracy: %.3f (%d cases)" % (oracle_acc, len(oracle_rows)))
    print("llm    accuracy: %.3f (%d cases)  model=%s" % (
        llm_acc, len(llm_rows), args.model))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"oracle": oracle_rows, "llm": llm_rows,
                       "model": args.model}, fh, indent=2)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--json", default="")
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
