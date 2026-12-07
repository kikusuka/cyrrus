"""M3.2 probe: does a real embedder close the paraphrase gap, and at what cost?

The main benchmark (bench.py) is stdlib-only and measures the zero-config
keyword default. This probe answers the one question it cannot: what a real
embedding model changes. It reuses bench.py's scenarios, injection function and
scoring rules, so its numbers are directly comparable, and adds the costs that
decide whether embeddings can be a default:

  recall        paraphrase probes hit (bench's paraphrase_no_overlap scenario)
  precision     distractor_rate / stale_leak on look-alike and correction
                scenarios, i.e. does the embedding pass invent matches?
  latency       wall time per retrieve, keyword vs embedding
  throughput    facts embedded per second (the cost model: the semantic pass
                re-embeds every non-keyword fact on EVERY query)
  storage       rows and bytes persisted for vectors (the cache is on by
                default; before it, every query re-encoded the corpus)
  load          model load time, paid once per process

Run:  python devtools/bench/embedding_probe.py
Requires the optional extra:  pip install "cyrrus[embeddings]"
"""

import argparse
import asyncio
import json
import os
import sqlite3
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bench  # noqa: E402  (sibling module, not a package)

from cyrrus.memory import MemoryVault  # noqa: E402

PARAPHRASE = "paraphrase_no_overlap"
PRECISION_SCENARIOS = (
    "near_dup_30",
    "updated_fact",
    "topic_switch",
    "correction_different_key",
    "preference_recall",
    "multi_user",
)
DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class _VaultHolder:
    """bench.inject_cyrrus() only needs `.vault`; keep the reuse honest."""

    def __init__(self, vault):
        self.vault = vault


def _build_vault(db_path, embedding_model=None, min_score=0.60):
    """Construct a vault, and report the load cost instead of hiding it."""
    started = time.perf_counter()
    kwargs = {"db_path": db_path}
    if embedding_model:
        kwargs["embedding_model"] = embedding_model
        kwargs["embedding_min_score"] = min_score
    vault = MemoryVault(**kwargs)
    # Force the model load now so the timing is attributed correctly.
    if embedding_model and vault._embedder is None:
        raise RuntimeError(
            "embedding model failed to load — install the extra: "
            'pip install "cyrrus[embeddings]"'
        )
    return vault, (time.perf_counter() - started) * 1000.0


async def _replay(steps, db_path, embedding_model=None, min_score=0.60):
    """Replay one bench scenario through cyrrus only, recording every probe."""
    vault, load_ms = _build_vault(db_path, embedding_model, min_score)
    holder = _VaultHolder(vault)
    probes = []
    for step in steps:
        if step["op"] == "store":
            await vault.upsert(
                step["session"],
                step["keyword"],
                str(step["value"]),
                bench.fact_tokens(step["keyword"], step["value"]),
            )
        elif step["op"] == "probe":
            started = time.perf_counter()
            injected = await bench.inject_cyrrus(holder, step["session"], step["query"])
            elapsed = (time.perf_counter() - started) * 1000.0
            recall, leak, tokens, drate, count = bench.score_probe(
                injected,
                step["need"],
                step["forbidden"],
                step.get("distractors", frozenset()),
            )
            probes.append(
                {
                    "query": step["query"],
                    "need": sorted(step["need"]),
                    "recall": recall,
                    "stale_leak": leak,
                    "tokens": tokens,
                    "distractor_rate": drate,
                    "injected": sorted(kw for kw, _v in injected),
                    "latency_ms": elapsed,
                }
            )
    vector_stats = _vector_stats(db_path)
    await vault._backend.close()
    return probes, load_ms, vector_stats


def _vector_stats(db_path):
    """Rows and bytes the vector cache actually persisted."""
    try:
        conn = sqlite3.connect(db_path)
        try:
            rows, dims = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(dim), 0) FROM fact_vectors"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return {"rows": 0, "bytes": 0}
    # float32 payload plus a small per-row overhead for hash/model/dim.
    return {"rows": rows, "bytes": rows * (dims * 4 // rows if rows else 0)}


async def _measure_throughput(vault, fact_count=200):
    """Facts embedded per second for the semantic pass' per-query work."""
    texts = [
        "note_field_%d: filler record about shipping number %d" % (i, i)
        for i in range(fact_count)
    ]
    started = time.perf_counter()
    list(vault._embedder.embed(texts))
    elapsed = time.perf_counter() - started
    return fact_count / elapsed if elapsed else float("inf"), elapsed * 1000.0


def _summarise(probes):
    recalls = [p["recall"] for p in probes] or [0.0]
    return {
        "recall": round(sum(recalls) / len(recalls), 3),
        "stale_leak": sum(p["stale_leak"] for p in probes),
        "mean_tokens": round(
            statistics.mean([p["tokens"] for p in probes] or [0]), 1
        ),
        "mean_distractor_rate": round(
            statistics.mean([p["distractor_rate"] for p in probes] or [0.0]), 3
        ),
        "median_latency_ms": round(
            statistics.median([p["latency_ms"] for p in probes] or [0]), 2
        ),
        "probes": len(probes),
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--thresholds",
        default="0.50,0.60,0.68,0.75",
        help="embedding_min_score values to sweep on the paraphrase scenario",
    )
    parser.add_argument("--json", default="")
    args = parser.parse_args()

    scenarios = {sc["name"]: sc for sc in bench.build_scenarios()}
    para = scenarios[PARAPHRASE]
    thresholds = [float(t) for t in args.thresholds.split(",") if t.strip()]

    out = {"model": args.model, "paraphrase": {}, "precision": {}, "cost": {}}

    with tempfile.TemporaryDirectory() as tmp:
        # --- baseline: the zero-config keyword default ---------------------
        kw_probes, kw_load, _kw_vectors = await _replay(
            para["steps"], os.path.join(tmp, "kw.db")
        )
        out["paraphrase"]["keyword"] = _summarise(kw_probes)
        out["cost"]["keyword_load_ms"] = round(kw_load, 1)

        # --- embedding at the shipping default, then a threshold sweep -----
        # The probe's "default" run follows MemoryVault's shipped default.
        default_threshold = 0.60 if 0.60 in thresholds else thresholds[0]
        emb_probes = None
        vector_stats = {"rows": 0, "bytes": 0}
        for idx, threshold in enumerate(thresholds):
            probes, load_ms, stats = await _replay(
                para["steps"],
                os.path.join(tmp, "emb_%d.db" % idx),
                embedding_model=args.model,
                min_score=threshold,
            )
            out["paraphrase"]["embed@%.2f" % threshold] = _summarise(probes)
            if threshold == default_threshold:
                emb_probes = probes
                vector_stats = stats
                out["cost"]["embed_load_ms"] = round(load_ms, 1)

        # --- precision: does the embedding pass invent matches? ------------
        # Swept across the same thresholds, because a threshold that recovers
        # paraphrases by admitting everything is not a win.
        for name in PRECISION_SCENARIOS:
            scenario = scenarios.get(name)
            if scenario is None:
                continue
            kw, _, _ = await _replay(
                scenario["steps"], os.path.join(tmp, "p_%s_kw.db" % name)
            )
            row = {"keyword": _summarise(kw)}
            for idx, threshold in enumerate(thresholds):
                em, _, _ = await _replay(
                    scenario["steps"],
                    os.path.join(tmp, "p_%s_%d.db" % (name, idx)),
                    embedding_model=args.model,
                    min_score=threshold,
                )
                row["embed@%.2f" % threshold] = _summarise(em)
            out["precision"][name] = row

        # --- cost: throughput of the per-query semantic pass ---------------
        vault, _ = _build_vault(
            os.path.join(tmp, "throughput.db"),
            embedding_model=args.model,
            min_score=default_threshold,
        )
        facts_per_second, embed_ms = await _measure_throughput(vault)
        out["cost"]["facts_per_second"] = round(facts_per_second, 1)
        out["cost"]["embed_200_facts_ms"] = round(embed_ms, 1)
        out["cost"]["vectors_persisted"] = vector_stats
        await vault._backend.close()

    # ---- report -----------------------------------------------------------
    print("\n## Paraphrase recall (bench scenario %s, 10 probes)\n" % PARAPHRASE)
    print("| system | recall | mean tokens | median retrieve ms |")
    print("|---|---|---|---|")
    for label, summary in out["paraphrase"].items():
        print(
            "| %s | %.3f | %.1f | %.2f |"
            % (label, summary["recall"], summary["mean_tokens"],
               summary["median_latency_ms"])
        )

    if emb_probes is not None:
        print("\n### Per-probe (embedding at the default threshold)\n")
        print("| query | hit | injected |")
        print("|---|---|---|")
        for kw_p, em_p in zip(kw_probes, emb_probes):
            hit = "yes" if em_p["recall"] >= 1.0 else "no"
            print(
                "| %s | %s | %s |"
                % (em_p["query"], hit, ", ".join(em_p["injected"]) or "(none)")
            )

    print("\n## Precision on look-alike and correction scenarios\n")
    print("Each cell is recall / stale leaks / distractor rate.\n")
    variants = list(next(iter(out["precision"].values())).keys())
    print("| scenario | %s |" % " | ".join(variants))
    print("|" + "---|" * (len(variants) + 1))
    for name, row in out["precision"].items():
        cells = []
        for label in variants:
            s = row[label]
            cells.append(
                "%.2f / %d / %.2f"
                % (s["recall"], s["stale_leak"], s["mean_distractor_rate"])
            )
        print("| %s | %s |" % (name, " | ".join(cells)))

    cost = out["cost"]
    print("\n## Cost\n")
    print("| metric | value |")
    print("|---|---|")
    print("| model load (ms, once per process) | %.1f |" % cost.get("embed_load_ms", 0))
    print("| keyword load (ms) | %.1f |" % cost.get("keyword_load_ms", 0))
    print("| facts embedded per second | %.1f |" % cost["facts_per_second"])
    print("| embedding 200 facts (ms) | %.1f |" % cost["embed_200_facts_ms"])
    persisted = cost.get("vectors_persisted", {"rows": 0, "bytes": 0})
    print(
        "| vectors persisted | %d rows, %d bytes |"
        % (persisted["rows"], persisted["bytes"])
    )
    print(
        "\nPer-query semantic cost = (non-keyword active facts) / %.0f facts/s."
        % cost["facts_per_second"]
    )

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(out, handle, indent=2)
        print("\nJSON written to %s" % args.json)


if __name__ == "__main__":
    asyncio.run(main())
