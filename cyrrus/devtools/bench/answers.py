"""M3.1 answer-quality harness: does memory actually improve ANSWERS?

bench.py measures which facts reach the context. This measures what a model
does with them, which is the claim that matters ("memory actually improves
answers") and the one the injection numbers cannot support.

Design constraints, all deliberate:

- **No AI judge.** Answers are graded by exact, deterministic rules against the
  facts the scenario planted: every required value must appear, no forbidden
  value may appear. A grader model would add three problems an injection
  benchmark cannot afford: unmeasurable drift between runs, a second model's
  failures mixed into the first's score, and a verdict that cannot be audited
  line by line. Copying a value out of the notes IS the task here.
- **Model-gated, never silent.** Offline (CI, a fresh box, no Ollama) the
  harness says NOT RUN and exits non-zero. It never fabricates a score.
- **Fixed decoding.** temperature 0 and a fixed seed, so a change in the table
  means a change in the system, not the sampler. A local model is still not
  bit-reproducible across versions; runs are compared on aggregates, not
  single answers.
- **Same scenarios and strategies as bench.py**, so an injection result and an
  answer result describe the same situation.

Run (needs any OpenAI-compatible endpoint; Ollama is the default):

    python devtools/bench/answers.py
    python devtools/bench/answers.py --model llama3.2:3b --per-scenario 5
    python devtools/bench/answers.py --json answers.json
"""

import argparse
import asyncio
import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bench  # noqa: E402  (sibling module, not a package)

SYSTEM_PROMPT = (
    "You answer from NOTES only. Reply with the shortest exact answer the "
    "notes support, copying the wording from the notes. If the notes do not "
    "contain the answer, reply exactly: I don't know."
)
# Normalised forms of a refusal. Kept explicit: "don't", "dont" and "do not"
# all appear in practice, and a refusal must not be scored as a wrong answer.
REFUSALS = ("i don t know", "i dont know", "i do not know")

DEFAULT_BASE_URL = os.environ.get("CYRRUS_BENCH_BASE_URL", "http://127.0.0.1:11434/v1")
DEFAULT_MODEL = os.environ.get("CYRRUS_BENCH_MODEL", "qwen2.5-coder:0.5b")


# --------------------------------------------------------------------------- #
# Grading: deterministic, no judge
# --------------------------------------------------------------------------- #
def normalize(text: str) -> str:
    """casefold, strip punctuation, collapse whitespace -- for comparison only."""
    text = (text or "").casefold()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _contains(answer: str, value: str) -> bool:
    needle = normalize(value)
    if not needle:
        return False
    return needle in normalize(answer)


def score_answer(answer: str, need: dict, forbidden) -> str:
    """One of: correct, stale, wrong, refused.

    - refused: the model declined. Not a failure of memory, and scored apart
      because a system that answers "I don't know" to everything would
      otherwise look identical to one that answers wrongly.
    - stale: the answer reproduces a fact the scenario says must be gone
      (superseded value, another user's fact, an expired topic).
    - correct: every needed value appears and no forbidden value does.
    - wrong: anything else.
    """
    text = normalize(answer)
    if not text or any(text.startswith(form) for form in REFUSALS):
        return "refused"
    if any(_contains(answer, value) for _key, value in forbidden):
        return "stale"
    if need and all(_contains(answer, value) for value in need.values()):
        return "correct"
    return "wrong"


# --------------------------------------------------------------------------- #
# Model client: OpenAI-compatible /chat/completions over urllib (stdlib only)
# --------------------------------------------------------------------------- #
class OpenAICompatibleModel:
    def __init__(self, base_url=DEFAULT_BASE_URL, model=DEFAULT_MODEL, timeout=120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _post(self, path, payload):
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def available(self):
        """True only if the endpoint answers and the model is listed."""
        try:
            with urllib.request.urlopen(self.base_url + "/models", timeout=10) as r:
                listing = json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError):
            return False
        names = {item.get("id", "") for item in listing.get("data", [])}
        return self.model in names

    def complete(self, messages):
        """Return (answer_text, prompt_tokens). Raises on transport failure."""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "seed": 1234,
            "max_tokens": 64,
        }
        body = self._post("/chat/completions", payload)
        choices = body.get("choices") or [{}]
        answer = (choices[0].get("message") or {}).get("content", "") or ""
        usage = body.get("usage") or {}
        return answer.strip(), int(usage.get("prompt_tokens") or 0)


class ScriptedModel:
    """Deterministic stand-in for tests: replays fixed answers, no network."""

    def __init__(self, answers):
        self.answers = answers  # question -> answer
        self.model = "scripted"
        self.calls = 0

    def available(self):
        return True

    def complete(self, messages):
        self.calls += 1
        question = messages[-1]["content"].split("QUESTION:")[-1].strip()
        return self.answers.get(question, "I don't know."), 0


# --------------------------------------------------------------------------- #
# Prompt construction
# --------------------------------------------------------------------------- #
def notes_text(facts):
    if not facts:
        return "NOTES:\n(none)"
    lines = ["NOTES:"]
    for keyword, value in facts:
        lines.append("- %s: %s" % (keyword.replace("_", " "), value))
    return "\n".join(lines)


def build_messages(question: str, facts):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "%s\n\nQUESTION: %s" % (notes_text(facts), question)},
    ]


async def inject_none(store, session, query):
    return []


STRATEGIES = dict(bench.SYSTEMS)
STRATEGIES["no_memory"] = inject_none


# --------------------------------------------------------------------------- #
# Harness
# --------------------------------------------------------------------------- #
async def evaluate(scenarios, model, per_scenario=3, strategy_names=None, verbose=False):
    """Ask every strategy's context, one question at a time, and grade it."""
    names = strategy_names or list(STRATEGIES)
    rows = []
    for scenario in scenarios:
        db_dir = tempfile.mkdtemp(prefix="cyrrus_answers_")
        try:
            store = bench.FactStore(db_dir)
            asked = 0
            for step in scenario["steps"]:
                if step["op"] == "store":
                    await store.store(step["session"], step["keyword"], step["value"])
                    continue
                if step["op"] == "say":
                    await store.say(step["session"], step["text"])
                    continue
                if step["op"] == "age":
                    store.age(step["session"], step["days"], step.get("keywords"))
                    continue
                if step["op"] != "probe":
                    continue
                if asked >= per_scenario:
                    continue
                asked += 1
                for name in names:
                    injected = await STRATEGIES[name](
                        store, step["session"], step["query"]
                    )
                    started = time.perf_counter()
                    try:
                        answer, prompt_tokens = model.complete(
                            build_messages(step["query"], injected)
                        )
                    except Exception as error:  # transport failure is a result
                        answer, prompt_tokens = "", 0
                        category = "error"
                        rows.append({
                            "scenario": scenario["name"], "query": step["query"],
                            "strategy": name, "answer": "",
                            "category": "error", "error": str(error),
                            "injected_tokens": sum(
                                bench.fact_tokens(k, v) for k, v in injected
                            ),
                            "prompt_tokens": 0,
                            "latency_ms": (time.perf_counter() - started) * 1000.0,
                        })
                        continue
                    elapsed = (time.perf_counter() - started) * 1000.0
                    category = score_answer(
                        answer, step["need"], step["forbidden"]
                    )
                    rows.append({
                        "scenario": scenario["name"],
                        "query": step["query"],
                        "strategy": name,
                        "answer": answer,
                        "category": category,
                        "injected_tokens": sum(
                            bench.fact_tokens(k, v) for k, v in injected
                        ),
                        "prompt_tokens": prompt_tokens,
                        "latency_ms": elapsed,
                    })
                    if verbose:
                        print(
                            "  %-22s %-12s %-8s %s"
                            % (scenario["name"], name, category, answer[:60])
                        )
        finally:
            shutil.rmtree(db_dir, ignore_errors=True)
    return rows


def summarise(rows, names):
    table = {}
    for name in names:
        mine = [r for r in rows if r["strategy"] == name]
        if not mine:
            continue
        total = len(mine)
        categories = [r["category"] for r in mine]
        table[name] = {
            "questions": total,
            "accuracy": round(categories.count("correct") / total, 3),
            "stale_answers": categories.count("stale"),
            "refusals": categories.count("refused"),
            "errors": categories.count("error"),
            "mean_prompt_tokens": round(
                statistics.mean([r["prompt_tokens"] for r in mine] or [0]), 1
            ),
            "mean_injected_tokens": round(
                statistics.mean([r["injected_tokens"] for r in mine] or [0]), 1
            ),
            "median_latency_ms": round(
                statistics.median([r["latency_ms"] for r in mine] or [0]), 1
            ),
        }
    return table


def print_table(table, model_name):
    print("\n## Answer accuracy (model: %s, temperature 0, exact-match grading)\n" % model_name)
    print("| system | correct | stale | refused | errors | prompt tokens | injected tokens | median ms |")
    print("|---|---|---|---|---|---|---|---|")
    for name, row in table.items():
        print(
            "| %s | %.3f | %d | %d | %d | %.1f | %.1f | %.1f |"
            % (name, row["accuracy"], row["stale_answers"], row["refusals"],
               row["errors"], row["mean_prompt_tokens"],
               row["mean_injected_tokens"], row["median_latency_ms"])
        )
    print(
        "\nAccuracy = share of questions whose answer contained every required "
        "value and no forbidden one. Stale = the answer reproduced a fact the "
        "scenario says must be gone."
    )


async def main_async(args):
    scenarios = {sc["name"]: sc for sc in bench.build_scenarios()}
    if args.scenarios:
        wanted = [name.strip() for name in args.scenarios.split(",") if name.strip()]
        missing = [name for name in wanted if name not in scenarios]
        if missing:
            print("Unknown scenario(s): %s" % ", ".join(missing))
            print("Available: %s" % ", ".join(scenarios))
            return 2
        scenario_list = [scenarios[name] for name in wanted]
    else:
        scenario_list = list(scenarios.values())

    if args.scripted:
        model = ScriptedModel(json.load(open(args.scripted, encoding="utf-8")))
    else:
        model = OpenAICompatibleModel(args.base_url, args.model, args.timeout)
        if not model.available():
            print("NOT RUN: no model available at %s (model %r not listed)."
                  % (args.base_url, args.model))
            print("Start Ollama or pass --base-url/--model. Nothing was measured.")
            return 2

    names = [n.strip() for n in args.strategies.split(",")] if args.strategies else None
    if names:
        unknown = [n for n in names if n not in STRATEGIES]
        if unknown:
            print("Unknown strategy/strategies: %s" % ", ".join(unknown))
            return 2

    started = time.perf_counter()
    rows = await evaluate(
        scenario_list, model, args.per_scenario,
        strategy_names=names, verbose=args.verbose,
    )
    elapsed = time.perf_counter() - started
    names = names or list(STRATEGIES)
    table = summarise(rows, names)
    print_table(table, getattr(model, "model", "?"))

    used = [r for r in rows if r["category"] != "error"]
    if used:
        print("\n%d graded answers, %d questions, %.1fs."
              % (len(used), len(used) // max(1, len(table)), elapsed))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(
                {"model": getattr(model, "model", "?"), "table": table, "rows": rows},
                handle, indent=2,
            )
        print("JSON written to %s" % args.json)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--per-scenario", type=int, default=3,
                        help="questions asked per scenario (default 3)")
    parser.add_argument("--scenarios", default="",
                        help="comma-separated scenario names (default: all)")
    parser.add_argument("--strategies", default="",
                        help="comma-separated strategy names (default: all)")
    parser.add_argument("--json", default="")
    parser.add_argument("--scripted", default="",
                        help="JSON file of question->answer, for offline checks")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
